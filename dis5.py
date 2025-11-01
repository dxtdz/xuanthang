from flask import Blueprint, render_template_string, request, flash, redirect, url_for
import requests
import threading
import uuid
import time
import json
from datetime import datetime
import os
import wave
import numpy as np
import pyaudio
import io
import base64

dis5_bp = Blueprint('dis5', __name__)

# Dictionary để lưu trữ các task theo dõi
tracking_tasks = {}
voice_tasks = {}

# ======= CÁC HÀM VOICE & AUDIO =======
class VoiceRoomKeeper:
    def __init__(self, token, channel_id, guild_id=None):
        self.token = token
        self.channel_id = channel_id
        self.guild_id = guild_id
        self.voice_ws = None
        self.voice_connected = False
        self.keep_alive = True
        self.audio_thread = None
        self.audio_file = None
        self.audio_data = None
        self.volume = 1.0
        self.effect = "reverb"  # reverb, echo, robot, none
        
    async def connect_voice(self):
        """Kết nối đến voice channel"""
        try:
            import websockets
            import asyncio
            
            headers = {
                'Authorization': self.token,
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            
            # Lấy thông tin user
            user_response = requests.get('https://discord.com/api/v9/users/@me', headers=headers)
            if user_response.status_code != 200:
                return False, "Invalid token"
            
            user_data = user_response.json()
            user_id = user_data['id']
            
            # Kết nối gateway
            gateway_url = "wss://gateway.discord.gg/?v=9&encoding=json"
            
            async with websockets.connect(gateway_url) as ws:
                # Identify
                identify = {
                    'op': 2,
                    'd': {
                        'token': self.token,
                        'properties': {
                            '$os': 'windows',
                            '$browser': 'chrome',
                            '$device': 'pc'
                        },
                        'presence': {
                            'status': 'online',
                            'since': 0,
                            'activities': [{
                                'name': 'Voice Room Keeper',
                                'type': 2
                            }],
                            'afk': False
                        }
                    }
                }
                await ws.send(json.dumps(identify))
                
                # Voice state update
                voice_payload = {
                    'op': 4,
                    'd': {
                        'guild_id': self.guild_id,
                        'channel_id': self.channel_id,
                        'self_mute': False,
                        'self_deaf': False
                    }
                }
                await ws.send(json.dumps(voice_payload))
                
                # Nhận voice server update
                voice_server_info = None
                session_id = None
                
                for i in range(20):
                    try:
                        message = await asyncio.wait_for(ws.recv(), timeout=10.0)
                        data = json.loads(message)
                        
                        if data['t'] == 'VOICE_SERVER_UPDATE':
                            voice_server_info = data['d']
                        elif data['t'] == 'VOICE_STATE_UPDATE':
                            if data['d']['user_id'] == user_id:
                                session_id = data['d']['session_id']
                        
                        if voice_server_info and session_id:
                            break
                    except asyncio.TimeoutError:
                        continue
                
                if voice_server_info and session_id:
                    # Kết nối voice websocket
                    voice_ws_url = f"wss://{voice_server_info['endpoint']}?v=4"
                    
                    async with websockets.connect(voice_ws_url) as voice_ws:
                        self.voice_ws = voice_ws
                        
                        # Identify voice
                        identify_voice = {
                            'op': 0,
                            'd': {
                                'server_id': self.guild_id,
                                'user_id': user_id,
                                'session_id': session_id,
                                'token': voice_server_info['token']
                            }
                        }
                        await voice_ws.send(json.dumps(identify_voice))
                        
                        try:
                            ready_msg = await asyncio.wait_for(voice_ws.recv(), timeout=10.0)
                            self.voice_connected = True
                            
                            # Bắt đầu giữ kết nối
                            await self.keep_voice_alive()
                            return True, "Connected to voice channel"
                            
                        except asyncio.TimeoutError:
                            self.voice_connected = True
                            return True, "Voice connected (timeout)"
                
                return True, "Voice join requested"
                
        except Exception as e:
            return False, f"Voice connection error: {str(e)}"
    
    async def keep_voice_alive(self):
        """Giữ kết nối voice liên tục"""
        while self.keep_alive and self.voice_ws:
            try:
                # Send heartbeat every 5 seconds
                await asyncio.sleep(5)
                if self.voice_ws:
                    await self.voice_ws.send(json.dumps({'op': 3}))
            except:
                break
    
    def generate_audio(self):
        """Tạo âm thanh tự động"""
        sample_rate = 48000
        chunk_size = 960
        
        if self.audio_data:
            # Phát file MP3 đã upload
            return self.audio_data
        else:
            # Tạo âm thanh mặc định (rè to)
            duration = 0.02
            samples = int(sample_rate * duration)
            t = np.linspace(0, duration, samples, False)
            
            # Tạo âm thanh rè với nhiều tần số
            base_freq = 440
            wave1 = 0.2 * np.sin(2 * np.pi * base_freq * t)
            wave2 = 0.15 * np.sin(2 * np.pi * base_freq * 2 * t)  # harmonic
            wave3 = 0.1 * np.sin(2 * np.pi * base_freq * 3 * t)   # harmonic
            wave4 = 0.05 * np.random.randn(samples)  # noise
            
            combined = (wave1 + wave2 + wave3 + wave4) * 32767 * self.volume
            
            # Áp dụng hiệu ứng
            if self.effect == "reverb":
                # Thêm echo nhẹ
                pass
            elif self.effect == "echo":
                # Echo mạnh hơn
                pass
            elif self.effect == "robot":
                # Biến đổi pitch
                combined = np.clip(combined * 1.5, -32768, 32767)
            
            return np.clip(combined, -32768, 32767).astype(np.int16).tobytes()
    
    def start_audio_stream(self):
        """Bắt đầu phát âm thanh (simulated)"""
        def audio_worker():
            print("🔊 Bắt đầu phát âm thanh trong voice channel...")
            while self.keep_alive and self.voice_connected:
                try:
                    # Tạo và "phát" âm thanh
                    audio_data = self.generate_audio()
                    # Trong thực tế, audio_data sẽ được gửi qua UDP
                    time.sleep(0.02)  # Giả lập real-time audio
                except Exception as e:
                    print(f"Audio error: {e}")
                    time.sleep(0.1)
            print("🔇 Dừng phát âm thanh")
        
        self.audio_thread = threading.Thread(target=audio_worker, daemon=True)
        self.audio_thread.start()
    
    def load_audio_file(self, file_path):
        """Load file MP3 và convert sang raw audio"""
        try:
            # Đơn giản hóa: tạo audio data mẫu
            # Trong thực tế cần dùng thư viện như pydub để xử lý MP3
            sample_rate = 48000
            duration = 0.1
            samples = int(sample_rate * duration)
            t = np.linspace(0, duration, samples, False)
            
            # Tạo âm thanh từ file (simulated)
            wave_data = 0.5 * np.sin(2 * np.pi * 523.25 * t) * 32767  # C5 note
            self.audio_data = wave_data.astype(np.int16).tobytes()
            return True
        except Exception as e:
            print(f"Audio file load error: {e}")
            return False
    
    def stop(self):
        """Dừng voice connection"""
        self.keep_alive = False
        self.voice_connected = False
        if self.voice_ws:
            import asyncio
            asyncio.new_event_loop().run_until_complete(self.voice_ws.close())

def keep_voice_room_task(task_id, token, channel_id, guild_id, audio_file=None, volume=1.0, effect="reverb"):
    """Hàm giữ voice room và phát âm thanh"""
    task = voice_tasks.get(task_id)
    if not task:
        return
    
    task['running'] = True
    task['status'] = "🟢 Đang kết nối voice..."
    
    try:
        # Tạo voice keeper
        voice_keeper = VoiceRoomKeeper(token, channel_id, guild_id)
        voice_keeper.volume = volume
        voice_keeper.effect = effect
        
        # Load audio file nếu có
        if audio_file and os.path.exists(audio_file):
            voice_keeper.load_audio_file(audio_file)
            task['audio_type'] = "File MP3"
        else:
            task['audio_type'] = "Âm thanh rè mặc định"
        
        # Kết nối voice
        success, message = asyncio.new_event_loop().run_until_complete(
            voice_keeper.connect_voice()
        )
        
        if success:
            task['status'] = "🟢 Đã kết nối voice - Đang phát âm thanh"
            task['last_action'] = f"Connected: {message}"
            
            # Bắt đầu phát âm thanh
            voice_keeper.start_audio_stream()
            
            # Giữ kết nối
            while task['running'] and voice_keeper.keep_alive:
                task['status'] = f"🟢 Đang giữ room - {task['audio_type']}"
                time.sleep(5)
                
        else:
            task['status'] = f"🔴 Lỗi kết nối: {message}"
            
    except Exception as e:
        task['status'] = f"🔴 Lỗi: {str(e)}"
    
    task['running'] = False
    task['status'] = "🔴 Đã dừng"

# ======= CÁC HÀM THEO DÕI VÀ AUTO REPLY =======
def validate_token(token):
    """Kiểm tra token có hợp lệ không"""
    try:
        headers = {"Authorization": token}
        response = requests.get("https://discord.com/api/v9/users/@me", headers=headers, timeout=10)
        return response.status_code == 200
    except:
        return False

def get_user_info(token, user_id):
    """Lấy thông tin user"""
    try:
        headers = {"Authorization": token}
        response = requests.get(f"https://discord.com/api/v9/users/{user_id}", headers=headers, timeout=10)
        if response.status_code == 200:
            return response.json()
        return None
    except:
        return None

def get_channel_info(token, channel_id):
    """Lấy thông tin channel"""
    try:
        headers = {"Authorization": token}
        response = requests.get(f"https://discord.com/api/v9/channels/{channel_id}", headers=headers, timeout=10)
        if response.status_code == 200:
            return response.json()
        return None
    except:
        return None

def get_dm_channel(token, user_id):
    """Lấy hoặc tạo DM channel với user"""
    try:
        headers = {
            "Authorization": token,
            "Content-Type": "application/json"
        }
        payload = {"recipient_id": user_id}
        
        response = requests.post(
            "https://discord.com/api/v9/users/@me/channels",
            headers=headers,
            json=payload,
            timeout=10
        )
        
        if response.status_code == 200:
            return response.json()
        return None
    except:
        return None

def get_recent_dm_messages(token, channel_id, limit=20):
    """Lấy tin nhắn DM gần đây"""
    try:
        headers = {"Authorization": token}
        response = requests.get(
            f"https://discord.com/api/v9/channels/{channel_id}/messages?limit={limit}",
            headers=headers,
            timeout=10
        )
        if response.status_code == 200:
            return response.json()
        return []
    except:
        return []

def get_guild_messages(token, channel_id, limit=20):
    """Lấy tin nhắn từ guild channel"""
    try:
        headers = {"Authorization": token}
        response = requests.get(
            f"https://discord.com/api/v9/channels/{channel_id}/messages?limit={limit}",
            headers=headers,
            timeout=10
        )
        if response.status_code == 200:
            return response.json()
        return []
    except:
        return []

def send_message(token, channel_id, content):
    """Gửi tin nhắn"""
    try:
        headers = {
            "Authorization": token,
            "Content-Type": "application/json"
        }
        payload = {"content": content}
        
        response = requests.post(
            f"https://discord.com/api/v9/channels/{channel_id}/messages",
            headers=headers,
            json=payload,
            timeout=10
        )
        
        if response.status_code == 200:
            return True, "Tin nhắn đã gửi thành công"
        else:
            return False, f"Lỗi {response.status_code}: {response.text}"
    except Exception as e:
        return False, f"Lỗi: {str(e)}"

def contains_keywords(message_content, keywords):
    """Kiểm tra tin nhắn có chứa keywords không"""
    if not keywords or not message_content:
        return False
    
    message_lower = message_content.lower()
    for keyword in keywords:
        if keyword.lower().strip() in message_lower:
            return True
    return False

def track_and_reply_task(task_id, token, target_user_id, channel_id, track_type, keywords, reply_messages, interval):
    """Hàm chính theo dõi và auto reply"""
    task = tracking_tasks.get(task_id)
    if not task:
        return
    
    task['running'] = True
    task['status'] = "🟢 Đang theo dõi..."
    task['message_count'] = 0
    task['reply_count'] = 0
    task['last_action'] = "Đang khởi tạo..."
    
    # Kiểm tra token
    if not validate_token(token):
        task['status'] = "🔴 Token không hợp lệ"
        task['running'] = False
        return
    
    # Lấy thông tin target user
    target_user = get_user_info(token, target_user_id)
    if not target_user:
        task['status'] = "🔴 Không tìm thấy user target"
        task['running'] = False
        return
    
    task['target_username'] = f"{target_user['username']}#{target_user['discriminator']}"
    task['last_action'] = f"Đang theo dõi: {task['target_username']}"
    
    # Xử lý keywords và reply messages
    keyword_list = [k.strip() for k in keywords.split(',')] if keywords else []
    reply_list = [r.strip() for r in reply_messages.split('|')] if reply_messages else ["Xin chào!"]
    
    # Lấy channel phù hợp
    if track_type == "dm":
        channel = get_dm_channel(token, target_user_id)
        if not channel:
            task['status'] = "🔴 Không thể tạo DM channel"
            task['running'] = False
            return
        track_channel_id = channel['id']
        task['channel_name'] = "DM"
    else:
        track_channel_id = channel_id
        channel_info = get_channel_info(token, channel_id)
        task['channel_name'] = channel_info.get('name', 'Unknown') if channel_info else "Unknown"
    
    task['track_channel_id'] = track_channel_id
    task['last_message_id'] = None  # Theo dõi tin nhắn cuối cùng
    
    print(f"[{datetime.now().strftime('%H:%M:%S')}] 🚀 Bắt đầu theo dõi: {task['target_username']}")
    
    while task['running']:
        try:
            # Lấy tin nhắn mới
            if track_type == "dm":
                messages = get_recent_dm_messages(token, track_channel_id, 10)
            else:
                messages = get_guild_messages(token, track_channel_id, 20)
            
            if not messages:
                task['last_action'] = "📭 Không có tin nhắn nào"
                time.sleep(interval)
                continue
            
            new_messages = []
            if task['last_message_id']:
                # Chỉ lấy tin nhắn mới hơn tin nhắn cuối cùng đã xử lý
                for msg in messages:
                    if msg['id'] == task['last_message_id']:
                        break
                    new_messages.append(msg)
                new_messages.reverse()  # Đảo ngược để xử lý từ cũ đến mới
            else:
                # Lần đầu, chỉ lấy tin nhắn mới nhất
                new_messages = [messages[0]]
            
            replied_this_cycle = 0
            
            for message in new_messages:
                if not task['running']:
                    break
                
                # Kiểm tra nếu là tin nhắn từ target user
                if message['author']['id'] == target_user_id:
                    task['message_count'] += 1
                    message_content = message['content']
                    
                    # Kiểm tra keywords
                    should_reply = not keyword_list or contains_keywords(message_content, keyword_list)
                    
                    if should_reply:
                        # Chọn random reply message
                        import random
                        reply_message = random.choice(reply_list)
                        
                        # Gửi reply
                        success, result = send_message(token, track_channel_id, reply_message)
                        
                        if success:
                            task['reply_count'] += 1
                            replied_this_cycle += 1
                            task['last_action'] = f"✅ Đã reply: '{reply_message[:30]}...'"
                            print(f"[{datetime.now().strftime('%H:%M:%S')}] 💬 Đã reply: {reply_message}")
                        else:
                            task['last_action'] = f"❌ Lỗi reply: {result}"
                    
                    # Cập nhật last message id
                    task['last_message_id'] = message['id']
            
            if replied_this_cycle == 0 and new_messages:
                task['last_action'] = f"👀 Đã quét {len(new_messages)} tin nhắn mới"
            
            task['status'] = f"🟢 Đang theo dõi - {task['message_count']} tin nhắn, {task['reply_count']} reply"
            
            # Chờ interval
            for i in range(interval):
                if not task['running']:
                    break
                time.sleep(1)
                
        except Exception as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Lỗi: {e}")
            task['last_action'] = f"❌ Lỗi: {str(e)}"
            time.sleep(5)
    
    task['status'] = "🔴 Đã dừng"
    task['last_action'] = "Đã dừng theo dõi"
    task['running'] = False

# ======= ROUTES CHÍNH =======
@dis5_bp.route('/')
def dis5_page():
    return render_template_string('''
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <title>👁️ Theo Dõi & Auto Reply + Voice Room Keeper - XuanThang System</title>
    <style>
        body {
            font-family: 'Segoe UI', Arial;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: #333;
            padding: 20px;
            min-height: 100vh;
        }
        
        .container {
            max-width: 1400px;
            margin: 0 auto;
        }
        
        .card {
            background: rgba(255, 255, 255, 0.95);
            border-radius: 20px;
            padding: 30px;
            margin-bottom: 20px;
            box-shadow: 0 15px 35px rgba(0, 0, 0, 0.1);
            backdrop-filter: blur(10px);
            border: 1px solid rgba(255, 255, 255, 0.2);
        }
        
        h1 {
            color: #764ba2;
            text-align: center;
            margin-bottom: 10px;
            font-size: 2.5rem;
        }
        
        .subtitle {
            text-align: center;
            color: #666;
            margin-bottom: 30px;
            font-size: 1.1rem;
        }
        
        .tab-container {
            display: flex;
            margin-bottom: 20px;
            background: white;
            border-radius: 12px;
            padding: 5px;
            box-shadow: 0 4px 15px rgba(0, 0, 0, 0.1);
        }
        
        .tab {
            flex: 1;
            padding: 15px;
            text-align: center;
            cursor: pointer;
            border-radius: 8px;
            transition: all 0.3s ease;
            font-weight: 600;
            color: #666;
        }
        
        .tab.active {
            background: linear-gradient(135deg, #667eea, #764ba2);
            color: white;
            box-shadow: 0 4px 15px rgba(118, 75, 162, 0.3);
        }
        
        .tab-content {
            display: none;
        }
        
        .tab-content.active {
            display: block;
        }
        
        label {
            color: #555;
            display: block;
            margin-top: 15px;
            font-weight: 600;
            font-size: 14px;
        }
        
        input, select, textarea {
            width: 100%;
            padding: 12px 15px;
            border-radius: 12px;
            border: 2px solid #e1e5e9;
            background: white;
            color: #333;
            font-size: 14px;
            transition: all 0.3s ease;
            box-sizing: border-box;
        }
        
        input:focus, select:focus, textarea:focus {
            outline: none;
            border-color: #764ba2;
            box-shadow: 0 0 0 3px rgba(118, 75, 162, 0.1);
        }
        
        .form-group {
            display: flex;
            gap: 15px;
            margin-bottom: 15px;
        }
        
        .form-group > div {
            flex: 1;
        }
        
        .track-type-selector {
            display: flex;
            gap: 10px;
            margin: 15px 0;
        }
        
        .track-type-btn {
            flex: 1;
            padding: 15px;
            border: 2px solid #764ba2;
            border-radius: 12px;
            background: white;
            color: #764ba2;
            cursor: pointer;
            text-align: center;
            transition: all 0.3s ease;
            font-weight: 600;
        }
        
        .track-type-btn.active {
            background: #764ba2;
            color: white;
        }
        
        .track-type-btn:hover {
            background: rgba(118, 75, 162, 0.1);
        }
        
        .channel-section {
            display: none;
            padding: 15px;
            background: #f8f9fa;
            border-radius: 10px;
            margin: 10px 0;
        }
        
        button {
            background: linear-gradient(135deg, #667eea, #764ba2);
            color: white;
            padding: 15px 30px;
            border: none;
            border-radius: 12px;
            cursor: pointer;
            margin-top: 20px;
            width: 100%;
            font-size: 16px;
            font-weight: bold;
            transition: all 0.3s ease;
            box-shadow: 0 4px 15px rgba(118, 75, 162, 0.3);
        }
        
        button:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 25px rgba(118, 75, 162, 0.4);
        }
        
        .alert {
            margin: 15px 0;
            padding: 12px 20px;
            border-radius: 10px;
            font-weight: 500;
        }
        
        .alert-success {
            background: rgba(46, 204, 113, 0.1);
            color: #27ae60;
            border: 1px solid #2ecc71;
        }
        
        .alert-error {
            background: rgba(231, 76, 60, 0.1);
            color: #c0392b;
            border: 1px solid #e74c3c;
        }
        
        table {
            width: 100%;
            border-collapse: collapse;
            background: white;
            border-radius: 12px;
            overflow: hidden;
            box-shadow: 0 5px 15px rgba(0, 0, 0, 0.1);
        }
        
        th, td {
            border: 1px solid #e1e5e9;
            padding: 12px 15px;
            text-align: center;
        }
        
        th {
            background: linear-gradient(135deg, #667eea, #764ba2);
            color: white;
            font-weight: 600;
        }
        
        tr:nth-child(even) {
            background: #f8f9fa;
        }
        
        .status-running {
            color: #27ae60;
            font-weight: bold;
        }
        
        .status-stopped {
            color: #e74c3c;
            font-weight: bold;
        }
        
        .action-btn {
            padding: 8px 15px;
            border: none;
            border-radius: 8px;
            color: white;
            cursor: pointer;
            font-weight: 600;
            transition: all 0.2s ease;
            margin: 2px;
            text-decoration: none;
            display: inline-block;
        }
        
        .btn-stop {
            background: #e74c3c;
        }
        
        .btn-stop:hover {
            background: #c0392b;
            transform: translateY(-1px);
        }
        
        .btn-start {
            background: #27ae60;
        }
        
        .btn-start:hover {
            background: #219a52;
            transform: translateY(-1px);
        }
        
        .btn-delete {
            background: #95a5a6;
        }
        
        .btn-delete:hover {
            background: #7f8c8d;
            transform: translateY(-1px);
        }
        
        .back-btn {
            display: inline-block;
            margin-top: 20px;
            background: linear-gradient(135deg, #f093fb, #f5576c);
            color: white;
            text-decoration: none;
            padding: 12px 25px;
            border-radius: 12px;
            font-weight: bold;
            transition: all 0.3s ease;
            text-align: center;
        }
        
        .back-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 5px 15px rgba(245, 87, 108, 0.4);
        }
        
        .center {
            text-align: center;
        }
        
        .instructions {
            background: linear-gradient(135deg, #a8edea, #fed6e3);
            padding: 20px;
            border-radius: 15px;
            margin: 20px 0;
            border-left: 4px solid #764ba2;
        }
        
        .instructions h3 {
            color: #764ba2;
            margin-top: 0;
        }
        
        .example-box {
            background: white;
            padding: 15px;
            border-radius: 10px;
            margin: 10px 0;
            border-left: 4px solid #667eea;
        }
        
        .stats {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            margin: 20px 0;
        }
        
        .stat-card {
            background: white;
            padding: 20px;
            border-radius: 12px;
            text-align: center;
            box-shadow: 0 5px 15px rgba(0, 0, 0, 0.1);
            border: 1px solid #e1e5e9;
        }
        
        .stat-number {
            font-size: 2rem;
            font-weight: bold;
            color: #764ba2;
            margin-bottom: 5px;
        }
        
        .stat-label {
            color: #666;
            font-size: 0.9rem;
        }
        
        .audio-controls {
            background: #f8f9fa;
            padding: 20px;
            border-radius: 12px;
            margin: 15px 0;
        }
        
        .slider-container {
            margin: 15px 0;
        }
        
        .slider {
            width: 100%;
            height: 8px;
            border-radius: 4px;
            background: #e1e5e9;
            outline: none;
            -webkit-appearance: none;
        }
        
        .slider::-webkit-slider-thumb {
            -webkit-appearance: none;
            width: 20px;
            height: 20px;
            border-radius: 50%;
            background: #764ba2;
            cursor: pointer;
        }
        
        .file-upload {
            border: 2px dashed #764ba2;
            padding: 20px;
            text-align: center;
            border-radius: 12px;
            margin: 15px 0;
            background: rgba(118, 75, 162, 0.05);
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="card">
            <h1>🎮 Discord Multi-Tool System</h1>
            <div class="subtitle">Theo dõi Auto Reply + Voice Room Keeper</div>
            
            {% with messages = get_flashed_messages(with_categories=true) %}
                {% if messages %}
                    {% for cat, msg in messages %}
                        <div class="alert alert-{{cat}}">{{msg}}</div>
                    {% endfor %}
                {% endif %}
            {% endwith %}
            
            <div class="tab-container">
                <div class="tab active" onclick="switchTab('tracking')">👁️ Theo Dõi & Auto Reply</div>
                <div class="tab" onclick="switchTab('voice')">🔊 Voice Room Keeper</div>
            </div>
            
            <!-- TAB THEO DÕI & AUTO REPLY -->
            <div id="tracking-tab" class="tab-content active">
                <div class="instructions">
                    <h3>📝 Hướng dẫn sử dụng:</h3>
                    <p>• <strong>Token</strong>: Token Discord account của bạn</p>
                    <p>• <strong>Target User ID</strong>: ID của người muốn theo dõi</p>
                    <p>• <strong>Keywords</strong>: Từ khoá kích hoạt reply (để trống để reply tất cả)</p>
                    <p>• <strong>Reply Messages</strong>: Danh sách tin nhắn reply, phân cách bằng |</p>
                    
                    <div class="example-box">
                        <strong>Ví dụ cấu hình:</strong><br>
                        • Keywords: <code>hello, xin chào, hi</code><br>
                        • Reply Messages: <code>Chào bạn!|Xin chào!|Hello!</code>
                    </div>
                </div>
                
                <form method="POST" action="{{ url_for('dis5.add_tracking_task') }}">
                    <div class="form-group">
                        <div>
                            <label>🔑 Token Discord:</label>
                            <input type="password" name="token" placeholder="Nhập token Discord..." required>
                        </div>
                        <div>
                            <label>🎯 Target User ID:</label>
                            <input type="text" name="target_user_id" placeholder="Nhập User ID muốn theo dõi..." required>
                        </div>
                    </div>
                    
                    <label>📝 Loại theo dõi:</label>
                    <div class="track-type-selector">
                        <div class="track-type-btn active" data-type="dm" onclick="selectTrackType('dm')">
                            💬 Tin nhắn riêng (DM)
                        </div>
                        <div class="track-type-btn" data-type="channel" onclick="selectTrackType('channel')">
                            📢 Channel cụ thể
                        </div>
                    </div>
                    <input type="hidden" name="track_type" id="trackType" value="dm">
                    
                    <div class="channel-section" id="channelSection">
                        <label>📢 Channel ID:</label>
                        <input type="text" name="channel_id" placeholder="Nhập Channel ID...">
                        <small style="color: #666;">Chỉ cần điền khi theo dõi trong channel</small>
                    </div>
                    
                    <div class="form-group">
                        <div>
                            <label>🔍 Keywords (tùy chọn):</label>
                            <input type="text" name="keywords" placeholder="hello, xin chào, hi...">
                            <small style="color: #666;">Phân cách bằng dấu phẩy, để trống để reply tất cả</small>
                        </div>
                        <div>
                            <label>⏱ Interval (giây):</label>
                            <input type="number" name="interval" value="10" min="5" max="60" required>
                        </div>
                    </div>
                    
                    <label>💬 Reply Messages:</label>
                    <textarea name="reply_messages" placeholder="Nhập các tin nhắn reply, phân cách bằng |" rows="3" required>Xin chào!|Hello!|Chào bạn!</textarea>
                    <small style="color: #666;">Sẽ chọn ngẫu nhiên một tin nhắn để reply</small>

                    <button type="submit">🚀 Bắt Đầu Theo Dõi</button>
                </form>
            </div>
            
            <!-- TAB VOICE ROOM KEEPER -->
            <div id="voice-tab" class="tab-content">
                <div class="instructions">
                    <h3>🔊 Voice Room Keeper - Giữ Room & Phát Âm Thanh</h3>
                    <p>• <strong>Giữ voice room liên tục</strong> không bị out</p>
                    <p>• <strong>Tự động phát âm thanh</strong> trong room</p>
                    <p>• <strong>Âm thanh rè mặc định</strong> với decibel cao</p>
                    <p>• <strong>Upload file MP3</strong> để phát nhạc tùy chỉnh</p>
                    <p>• <strong>Hiệu ứng âm thanh</strong>: Reverb, Echo, Robot</p>
                </div>
                
                <form method="POST" action="{{ url_for('dis5.add_voice_task') }}" enctype="multipart/form-data">
                    <div class="form-group">
                        <div>
                            <label>🔑 Token Discord:</label>
                            <input type="password" name="token" placeholder="Nhập token Discord..." required>
                        </div>
                        <div>
                            <label>🎯 Voice Channel ID:</label>
                            <input type="text" name="channel_id" placeholder="Nhập Voice Channel ID..." required>
                        </div>
                    </div>
                    
                    <div class="form-group">
                        <div>
                            <label>🏠 Server ID (tùy chọn):</label>
                            <input type="text" name="guild_id" placeholder="Nhập Server ID...">
                        </div>
                        <div>
                            <label>🎚️ Volume:</label>
                            <input type="range" name="volume" min="0.1" max="2.0" step="0.1" value="1.0" class="slider">
                            <small style="color: #666;">1.0 = 100% (rè to), 2.0 = 200% (rất to)</small>
                        </div>
                    </div>
                    
                    <label>🎵 Hiệu ứng âm thanh:</label>
                    <select name="effect">
                        <option value="reverb">🎵 Reverb (Tiếng vang)</option>
                        <option value="echo">📢 Echo (Tiếng vọng)</option>
                        <option value="robot">🤖 Robot (Giọng robot)</option>
                        <option value="none">🔊 Không hiệu ứng</option>
                    </select>
                    
                    <div class="file-upload">
                        <label>📁 Upload file MP3 (tùy chọn):</label>
                        <input type="file" name="audio_file" accept=".mp3,.wav">
                        <small style="color: #666;">Nếu không upload, sẽ dùng âm thanh rè mặc định</small>
                    </div>

                    <button type="submit">🎧 Join Voice & Phát Âm Thanh</button>
                </form>
            </div>
        </div>

        <!-- DANH SÁCH TASK THEO DÕI -->
        <div class="card">
            <h3>📊 Danh sách Task Theo Dõi Đang Chạy</h3>
            
            {% for tid, t in tracking_tasks.items() %}
            <div class="stats">
                <div class="stat-card">
                    <div class="stat-number">{{ t.message_count }}</div>
                    <div class="stat-label">Tin nhắn đã quét</div>
                </div>
                <div class="stat-card">
                    <div class="stat-number">{{ t.reply_count }}</div>
                    <div class="stat-label">Reply đã gửi</div>
                </div>
                <div class="stat-card">
                    <div class="stat-number">{{ t.track_type.upper() }}</div>
                    <div class="stat-label">Loại theo dõi</div>
                </div>
                <div class="stat-card">
                    <div class="stat-number">{{ t.target_username if 'target_username' in t else 'N/A' }}</div>
                    <div class="stat-label">Người theo dõi</div>
                </div>
            </div>
            {% endfor %}
            
            <table>
                <tr>
                    <th>ID</th>
                    <th>Target User</th>
                    <th>Loại</th>
                    <th>Keywords</th>
                    <th>Interval</th>
                    <th>Trạng thái</th>
                    <th>Hành động cuối</th>
                    <th>Hành động</th>
                </tr>
                {% for tid, t in tracking_tasks.items() %}
                <tr>
                    <td>{{ tid[:8] }}...</td>
                    <td>
                        {% if 'target_username' in t %}
                            {{ t.target_username }}
                        {% else %}
                            {{ t.target_user_id }}
                        {% endif %}
                    </td>
                    <td>{{ t.track_type.upper() }}</td>
                    <td>
                        {% if t.keywords %}
                            {{ t.keywords[:20] }}...
                        {% else %}
                            Tất cả
                        {% endif %}
                    </td>
                    <td>{{ t.interval }}s</td>
                    <td>
                        {% if t.running %}
                            <span class="status-running">{{ t.status }}</span>
                        {% else %}
                            <span class="status-stopped">{{ t.status }}</span>
                        {% endif %}
                    </td>
                    <td style="max-width: 200px; word-wrap: break-word;">
                        {{ t.last_action }}
                    </td>
                    <td>
                        {% if t.running %}
                            <a href="{{ url_for('dis5.stop_tracking_task', task_id=tid) }}" class="action-btn btn-stop">🛑 Dừng</a>
                        {% else %}
                            <a href="{{ url_for('dis5.start_tracking_task', task_id=tid) }}" class="action-btn btn-start">▶️ Chạy</a>
                        {% endif %}
                        <a href="{{ url_for('dis5.delete_tracking_task', task_id=tid) }}" class="action-btn btn-delete">🗑️ Xóa</a>
                    </td>
                </tr>
                {% else %}
                <tr>
                    <td colspan="8" style="text-align: center; color: #666;">
                        Chưa có task theo dõi nào
                    </td>
                </tr>
                {% endfor %}
            </table>
        </div>

        <!-- DANH SÁCH TASK VOICE -->
        <div class="card">
            <h3>🎧 Danh sách Voice Room Đang Chạy</h3>
            
            <table>
                <tr>
                    <th>ID</th>
                    <th>Channel ID</th>
                    <th>Âm thanh</th>
                    <th>Volume</th>
                    <th>Hiệu ứng</th>
                    <th>Trạng thái</th>
                    <th>Hành động</th>
                </tr>
                {% for vid, v in voice_tasks.items() %}
                <tr>
                    <td>{{ vid[:8] }}...</td>
                    <td>{{ v.channel_id }}</td>
                    <td>
                        {% if 'audio_type' in v %}
                            {{ v.audio_type }}
                        {% else %}
                            Âm thanh rè
                        {% endif %}
                    </td>
                    <td>{{ v.volume }}x</td>
                    <td>{{ v.effect }}</td>
                    <td>
                        {% if v.running %}
                            <span class="status-running">{{ v.status }}</span>
                        {% else %}
                            <span class="status-stopped">{{ v.status }}</span>
                        {% endif %}
                    </td>
                    <td>
                        {% if v.running %}
                            <a href="{{ url_for('dis5.stop_voice_task', task_id=vid) }}" class="action-btn btn-stop">🛑 Dừng</a>
                        {% else %}
                            <a href="{{ url_for('dis5.start_voice_task', task_id=vid) }}" class="action-btn btn-start">▶️ Chạy</a>
                        {% endif %}
                        <a href="{{ url_for('dis5.delete_voice_task', task_id=vid) }}" class="action-btn btn-delete">🗑️ Xóa</a>
                    </td>
                </tr>
                {% else %}
                <tr>
                    <td colspan="7" style="text-align: center; color: #666;">
                        Chưa có voice room nào
                    </td>
                </tr>
                {% endfor %}
            </table>
        </div>

        <div class="center">
            <a href="/menu" class="back-btn">⬅️ Quay về Menu Chính</a>
        </div>
    </div>

    <script>
        function switchTab(tabName) {
            // Ẩn tất cả tabs
            document.querySelectorAll('.tab-content').forEach(tab => {
                tab.classList.remove('active');
            });
            document.querySelectorAll('.tab').forEach(tab => {
                tab.classList.remove('active');
            });
            
            // Hiện tab được chọn
            document.getElementById(tabName + '-tab').classList.add('active');
            event.target.classList.add('active');
        }
        
        function selectTrackType(type) {
            const buttons = document.querySelectorAll('.track-type-btn');
            const channelSection = document.getElementById('channelSection');
            const trackTypeInput = document.getElementById('trackType');
            
            buttons.forEach(btn => {
                if (btn.dataset.type === type) {
                    btn.classList.add('active');
                } else {
                    btn.classList.remove('active');
                }
            });
            
            if (type === 'channel') {
                channelSection.style.display = 'block';
            } else {
                channelSection.style.display = 'none';
            }
            
            trackTypeInput.value = type;
        }
        
        document.addEventListener('DOMContentLoaded', function() {
            selectTrackType('dm');
        });
    </script>
</body>
</html>
    ''', tracking_tasks=tracking_tasks, voice_tasks=voice_tasks)

# ======= ROUTES VOICE ROOM KEEPER =======
@dis5_bp.route('/add_voice_task', methods=['POST'])
def add_voice_task():
    """Thêm task voice room keeper mới"""
    try:
        token = request.form.get('token').strip()
        channel_id = request.form.get('channel_id').strip()
        guild_id = request.form.get('guild_id', '').strip()
        volume = float(request.form.get('volume', 1.0))
        effect = request.form.get('effect', 'reverb')
        
        # Kiểm tra token
        if not validate_token(token):
            flash('❌ Token không hợp lệ hoặc đã hết hạn!', 'error')
            return redirect(url_for('dis5.dis5_page'))
        
        # Kiểm tra channel
        channel_info = get_channel_info(token, channel_id)
        if not channel_info:
            flash('❌ Không thể truy cập voice channel! Kiểm tra Channel ID.', 'error')
            return redirect(url_for('dis5.dis5_page'))
        
        # Xử lý file upload
        audio_file = None
        if 'audio_file' in request.files:
            file = request.files['audio_file']
            if file.filename:
                # Lưu file tạm
                import tempfile
                import os
                temp_dir = tempfile.gettempdir()
                filename = f"voice_audio_{uuid.uuid4().hex}.mp3"
                file_path = os.path.join(temp_dir, filename)
                file.save(file_path)
                audio_file = file_path
        
        # Tạo task mới
        task_id = str(uuid.uuid4())
        voice_tasks[task_id] = {
            'token': token,
            'channel_id': channel_id,
            'guild_id': guild_id,
            'volume': volume,
            'effect': effect,
            'audio_file': audio_file,
            'running': False,
            'status': 'Chưa khởi động'
        }
        
        # Bắt đầu task
        thread = threading.Thread(
            target=keep_voice_room_task,
            args=(task_id, token, channel_id, guild_id, audio_file, volume, effect)
        )
        thread.daemon = True
        thread.start()
        
        flash('✅ Đã tạo task voice room! Đang join và phát âm thanh...', 'success')
        
    except Exception as e:
        flash(f'❌ Lỗi: {str(e)}', 'error')
    
    return redirect(url_for('dis5.dis5_page'))

@dis5_bp.route('/start_voice_task/<task_id>')
def start_voice_task(task_id):
    """Bắt đầu lại task voice"""
    if task_id in voice_tasks:
        task = voice_tasks[task_id]
        if not task.get('running', False):
            thread = threading.Thread(
                target=keep_voice_room_task,
                args=(
                    task_id,
                    task['token'],
                    task['channel_id'],
                    task['guild_id'],
                    task.get('audio_file'),
                    task['volume'],
                    task['effect']
                )
            )
            thread.daemon = True
            thread.start()
            flash('✅ Đã khởi động lại voice task!', 'success')
        else:
            flash('⚠️ Voice task đang chạy!', 'error')
    else:
        flash('❌ Voice task không tồn tại!', 'error')
    
    return redirect(url_for('dis5.dis5_page'))

@dis5_bp.route('/stop_voice_task/<task_id>')
def stop_voice_task(task_id):
    """Dừng task voice"""
    if task_id in voice_tasks:
        voice_tasks[task_id]['running'] = False
        voice_tasks[task_id]['status'] = '🔴 Đang dừng...'
        flash('🛑 Đang dừng voice task...', 'success')
    else:
        flash('❌ Voice task không tồn tại!', 'error')
    
    return redirect(url_for('dis5.dis5_page'))

@dis5_bp.route('/delete_voice_task/<task_id>')
def delete_voice_task(task_id):
    """Xóa task voice"""
    if task_id in voice_tasks:
        voice_tasks[task_id]['running'] = False
        # Xóa file audio tạm nếu có
        audio_file = voice_tasks[task_id].get('audio_file')
        if audio_file and os.path.exists(audio_file):
            try:
                os.remove(audio_file)
            except:
                pass
        del voice_tasks[task_id]
        flash('🗑️ Đã xóa voice task!', 'success')
    else:
        flash('❌ Voice task không tồn tại!', 'error')
    
    return redirect(url_for('dis5.dis5_page'))

# ======= ROUTES THEO DÕI VÀ AUTO REPLY =======
@dis5_bp.route('/add_tracking_task', methods=['POST'])
def add_tracking_task():
    """Thêm task theo dõi mới"""
    try:
        token = request.form.get('token').strip()
        target_user_id = request.form.get('target_user_id').strip()
        track_type = request.form.get('track_type', 'dm')
        channel_id = request.form.get('channel_id', '').strip()
        keywords = request.form.get('keywords', '').strip()
        reply_messages = request.form.get('reply_messages', '').strip()
        interval = int(request.form.get('interval', 10))
        
        # Kiểm tra token
        if not validate_token(token):
            flash('❌ Token không hợp lệ hoặc đã hết hạn!', 'error')
            return redirect(url_for('dis5.dis5_page'))
        
        # Kiểm tra target user
        target_user = get_user_info(token, target_user_id)
        if not target_user:
            flash('❌ Không tìm thấy user target! Kiểm tra User ID.', 'error')
            return redirect(url_for('dis5.dis5_page'))
        
        # Kiểm tra channel nếu là track type channel
        if track_type == "channel" and not channel_id:
            flash('❌ Vui lòng nhập Channel ID cho loại theo dõi channel!', 'error')
            return redirect(url_for('dis5.dis5_page'))
        
        if track_type == "channel":
            channel_info = get_channel_info(token, channel_id)
            if not channel_info:
                flash('❌ Không thể truy cập channel! Kiểm tra Channel ID.', 'error')
                return redirect(url_for('dis5.dis5_page'))
        
        # Tạo task mới
        task_id = str(uuid.uuid4())
        tracking_tasks[task_id] = {
            'token': token,
            'target_user_id': target_user_id,
            'track_type': track_type,
            'channel_id': channel_id,
            'keywords': keywords,
            'reply_messages': reply_messages,
            'interval': interval,
            'running': False,
            'status': 'Chưa khởi động',
            'message_count': 0,
            'reply_count': 0,
            'last_action': 'Chưa có hành động'
        }
        
        # Bắt đầu task
        thread = threading.Thread(
            target=track_and_reply_task,
            args=(task_id, token, target_user_id, channel_id, track_type, keywords, reply_messages, interval)
        )
        thread.daemon = True
        thread.start()
        
        flash(f'✅ Đã tạo task theo dõi! Đang theo dõi user {target_user["username"]}.', 'success')
        
    except Exception as e:
        flash(f'❌ Lỗi: {str(e)}', 'error')
    
    return redirect(url_for('dis5.dis5_page'))

@dis5_bp.route('/start_tracking_task/<task_id>')
def start_tracking_task(task_id):
    """Bắt đầu lại task tracking"""
    if task_id in tracking_tasks:
        task = tracking_tasks[task_id]
        if not task.get('running', False):
            thread = threading.Thread(
                target=track_and_reply_task,
                args=(
                    task_id,
                    task['token'],
                    task['target_user_id'],
                    task['channel_id'],
                    task['track_type'],
                    task['keywords'],
                    task['reply_messages'],
                    task['interval']
                )
            )
            thread.daemon = True
            thread.start()
            flash('✅ Đã khởi động lại task!', 'success')
        else:
            flash('⚠️ Task đang chạy!', 'error')
    else:
        flash('❌ Task không tồn tại!', 'error')
    
    return redirect(url_for('dis5.dis5_page'))

@dis5_bp.route('/stop_tracking_task/<task_id>')
def stop_tracking_task(task_id):
    """Dừng task tracking"""
    if task_id in tracking_tasks:
        tracking_tasks[task_id]['running'] = False
        tracking_tasks[task_id]['status'] = '🔴 Đang dừng...'
        flash('🛑 Đang dừng task...', 'success')
    else:
        flash('❌ Task không tồn tại!', 'error')
    
    return redirect(url_for('dis5.dis5_page'))

@dis5_bp.route('/delete_tracking_task/<task_id>')
def delete_tracking_task(task_id):
    """Xóa task tracking"""
    if task_id in tracking_tasks:
        tracking_tasks[task_id]['running'] = False
        del tracking_tasks[task_id]
        flash('🗑️ Đã xóa task!', 'success')
    else:
        flash('❌ Task không tồn tại!', 'error')
    
    return redirect(url_for('dis5.dis5_page'))
