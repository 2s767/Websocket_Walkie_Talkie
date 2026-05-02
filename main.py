import json
from typing import Dict, Set
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Walkie Talkie API")

# CORS middleware (Flutter uchun)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Production da specific originlarni kiriting
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ConnectionManager:
    """Xonalar va foydalanuvchilarni boshqaruvchi klass"""

    def __init__(self):
        # {room_id: {user_id: WebSocket}}
        self.rooms: Dict[str, Dict[str, WebSocket]] = {}
        # {room_id: {user_id}}
        self.speaking_users: Dict[str, Set[str]] = {}

    async def connect(self, room_id: str, user_id: str, websocket: WebSocket):
        """Foydalanuvchini xonaga ulash"""
        await websocket.accept()

        if room_id not in self.rooms:
            self.rooms[room_id] = {}
            self.speaking_users[room_id] = set()

        # FIX 3: Yangi foydalanuvchiga mavjud a'zolar ro'yxatini yuborish
        existing_members = list(self.rooms[room_id].keys())
        for existing_user_id in existing_members:
            try:
                await websocket.send_json({
                    "type": "user_joined",
                    "user_id": existing_user_id,
                })
            except Exception as e:
                print(f"Error sending existing member {existing_user_id} to new user: {e}")

        self.rooms[room_id][user_id] = websocket
        print(f"User {user_id} connected to room {room_id}")

        # Boshqa foydalanuvchilarga yangi a'zo haqida xabar berish
        await self.broadcast_user_joined(room_id, user_id)

    def disconnect(self, room_id: str, user_id: str):
        """Foydalanuvchini xonadan uzib olish"""
        if room_id in self.rooms and user_id in self.rooms[room_id]:
            del self.rooms[room_id][user_id]
            if room_id in self.speaking_users and user_id in self.speaking_users[room_id]:
                self.speaking_users[room_id].discard(user_id)

            # Agar xona bo'sh bo'lsa, ochirib tashlash
            if not self.rooms[room_id]:
                del self.rooms[room_id]
                del self.speaking_users[room_id]

            print(f"User {user_id} disconnected from room {room_id}")
            return True
        return False

    async def relay_audio(self, room_id: str, sender_id: str, audio_data: bytes):
        """Audio ni boshqa xona a'zolariga uzatish (faqat gapirayotgan bo'lsa)"""
        if room_id not in self.rooms:
            return

        # FIX 2: Faqat start_talking JSON bilan belgilangan foydalanuvchi audio yuborishi kerak
        if sender_id not in self.speaking_users.get(room_id, set()):
            # start_talking xabari kelmagan bo'lsa audio yubormaslik
            return

        # Boshqa hamma foydalanuvchilarga audio yuborish (sender except)
        for user_id, websocket in list(self.rooms[room_id].items()):
            if user_id != sender_id:
                try:
                    await websocket.send_bytes(audio_data)
                except Exception as e:
                    print(f"Error sending audio to {user_id}: {e}")

    async def broadcast_start_talking(self, room_id: str, user_id: str):
        """FIX 1: Kimdir gapirishni boshladi — boshqalarga JSON yuborish"""
        message = {
            "type": "start_talking",
            "user_id": user_id,
        }
        for uid, websocket in list(self.rooms[room_id].items()):
            if uid != user_id:
                try:
                    await websocket.send_json(message)
                except Exception as e:
                    print(f"Error sending start_talking to {uid}: {e}")

    async def broadcast_stop_talking(self, room_id: str, user_id: str):
        """FIX 1: Kimdir gapirishni to'xtatdi — boshqalarga JSON yuborish"""
        message = {
            "type": "stop_talking",
            "user_id": user_id,
        }
        for uid, websocket in list(self.rooms[room_id].items()):
            if uid != user_id:
                try:
                    await websocket.send_json(message)
                except Exception as e:
                    print(f"Error sending stop_talking to {uid}: {e}")

    async def broadcast_user_joined(self, room_id: str, user_id: str):
        """Xonaga foydalanuvchi qo'shilganini boshqalarga xabar qilish"""
        message = {
            "type": "user_joined",
            "user_id": user_id,
        }
        for uid, websocket in list(self.rooms[room_id].items()):
            if uid != user_id:
                try:
                    await websocket.send_json(message)
                except Exception as e:
                    print(f"Error sending join message to {uid}: {e}")

    async def broadcast_user_left(self, room_id: str, user_id: str):
        """Foydalanuvchi xonadan chiqganini boshqalarga xabar qilish"""
        message = {
            "type": "user_left",
            "user_id": user_id,
        }
        if room_id not in self.rooms:
            return
        for uid, websocket in list(self.rooms[room_id].items()):
            try:
                await websocket.send_json(message)
            except Exception as e:
                print(f"Error sending leave message to {uid}: {e}")

    def stop_speaking(self, room_id: str, user_id: str):
        """Foydalanuvchi gapirayotgan holatdan chiqarish"""
        if room_id in self.speaking_users:
            self.speaking_users[room_id].discard(user_id)


manager = ConnectionManager()


@app.get("/")
async def root():
    """Health check endpoint"""
    return {"status": "ok", "message": "Walkie Talkie Server Running"}


@app.get("/rooms")
async def list_rooms():
    """Faol xonalarni ro'yxati"""
    return {"rooms": list(manager.rooms.keys())}


@app.websocket("/ws/{room_id}/{user_id}")
async def websocket_endpoint(websocket: WebSocket, room_id: str, user_id: str):
    """
    WebSocket endpoint for real-time audio streaming

    Qabul qilinadigan xabarlar:
    - Binary: Audio chunks (PCM 16-bit, 16kHz, mono)
    - JSON: Control messages (start_talking, stop_talking)
    """
    await manager.connect(room_id, user_id, websocket)

    try:
        while True:
            # Xabarni kutish
            message = await websocket.receive()

            # ✅ Disconnect message — loopdan chiqish (RuntimeError oldini olish)
            if message.get("type") == "websocket.disconnect":
                break

            # Binary audio kelganda
            if "bytes" in message and message["bytes"] is not None:
                audio_data = message["bytes"]
                await manager.relay_audio(room_id, user_id, audio_data)

            # Text (JSON) xabarlar kelganda
            elif "text" in message and message["text"] is not None:
                try:
                    data = json.loads(message["text"])
                    msg_type = data.get("type")

                    if msg_type == "start_talking":
                        manager.speaking_users[room_id].add(user_id)
                        print(f"User {user_id} started talking")
                        await manager.broadcast_start_talking(room_id, user_id)

                    elif msg_type == "stop_talking":
                        manager.stop_speaking(room_id, user_id)
                        print(f"User {user_id} stopped talking")
                        await manager.broadcast_stop_talking(room_id, user_id)

                except json.JSONDecodeError:
                    print(f"Invalid JSON received from {user_id}")

    except WebSocketDisconnect:
        pass  # websocket.disconnect message bilan allaqachon handle qilinadi
    except Exception as e:
        print(f"Unexpected error for {user_id}: {e}")
    finally:
        # Har doim — disconnect message yoki exception bo'lsin — cleanup
        disconnected = manager.disconnect(room_id, user_id)
        if disconnected:
            await manager.broadcast_user_left(room_id, user_id)
            print(f"User {user_id} left room {room_id}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
