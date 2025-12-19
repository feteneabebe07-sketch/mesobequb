import os
import django
import logging
from datetime import datetime

import socketio
from django.utils import timezone

# ==============================
# Django setup
# ==============================
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "equb_project.settings")
django.setup()

from equb_app.models import Equb
from equb_app.tasks import send_initial_equb_data

# ==============================
# Logging
# ==============================
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ==============================
# Socket.IO server (SAFE MODE)
# ==============================
sio = socketio.Server(
    async_mode="threading",
    cors_allowed_origins="*",
)
app = socketio.WSGIApp(sio)

# ==============================
# Connected clients
# ==============================
connected_clients = {}

# ==============================
# Events
# ==============================

@sio.event
def connect(sid, environ):
    connected_clients[sid] = {"connected_at": timezone.now(), "rooms": set()}
    logger.info(f"✅ Client connected: {sid}")

    sio.emit(
        "connected",
        {"message": "Connected", "timestamp": timezone.now().isoformat()},
        room=sid,
    )

@sio.event
def join_equb(sid, data):
    """Join a specific equb room"""
    equb_id = data.get('equb_id')
    if not equb_id:
        return

    try:
        equb = Equb.objects.get(id=equb_id)

        if equb.status not in ['active', 'forming']:
            logger.info(f"⏸️ Client {sid} tried to join inactive equb {equb_id}")
            sio.emit('equb_not_active', {
                'equb_id': equb_id,
                'message': f'Equb {equb.name_en} is not active or forming (status: {equb.status})',
                'timestamp': datetime.now().isoformat()
            }, room=sid)
            return

        room_name = f"equb_{equb_id}"
        sio.enter_room(sid, room_name)
        connected_clients[sid]['rooms'].add(room_name)
        logger.info(f"🎯 Client {sid} joined {equb.status} equb {equb_id}")

        # Send initial equb data via Celery task
        send_initial_equb_data.delay(equb_id)

        sio.emit('joined_equb', {
            'equb_id': equb_id,
            'equb_status': equb.status,
            'message': f'Ready for events of {equb.status} equb {equb_id}',
            'timestamp': datetime.now().isoformat()
        }, room=sid)

    except Equb.DoesNotExist:
        logger.error(f"Equb {equb_id} not found")
        sio.emit('equb_not_found', {
            'equb_id': equb_id,
            'message': f'Equb {equb_id} not found',
            'timestamp': datetime.now().isoformat()
        }, room=sid)

@sio.event
def leave_equb(sid, data):
    """Leave equb room"""
    equb_id = data.get('equb_id')
    if equb_id:
        room_name = f"equb_{equb_id}"
        sio.leave_room(sid, room_name)
        if sid in connected_clients and room_name in connected_clients[sid]['rooms']:
            connected_clients[sid]['rooms'].remove(room_name)
        logger.info(f"🚪 Client {sid} left equb {equb_id}")

# ==============================
# Celery event broadcasters
# ==============================
@sio.event
def equb_initial_data(sid, data):
    equb_id = data.get('equb_id')
    if equb_id:
        room_name = f"equb_{equb_id}"
        logger.info(f"📊 Broadcasting initial data to equb {equb_id}")
        sio.emit('equb_initial_data', data, room=room_name)

@sio.event
def equb_countdown(sid, data):
    equb_id = data.get('equb_id')
    if equb_id:
        room_name = f"equb_{equb_id}"
        logger.info(f"⏳ Broadcasting countdown to equb {equb_id}")
        sio.emit('equb_countdown', data, room=room_name)

@sio.event
def weekly_winners(sid, data):
    equb_id = data.get('equb_id')
    if equb_id:
        room_name = f"equb_{equb_id}"
        logger.info(f"📢 Broadcasting weekly winners for equb {equb_id}")
        sio.emit('weekly_winners', data, room=room_name)

@sio.event
def draw_started(sid, data):
    equb_id = data.get('equb_id')
    if equb_id:
        room_name = f"equb_{equb_id}"
        logger.info(f"🎰 Broadcasting draw started for equb {equb_id}")
        sio.emit('draw_started', data, room=room_name)

@sio.event
def wheel_spin_start(sid, data):
    equb_id = data.get('equb_id')
    if equb_id:
        room_name = f"equb_{equb_id}"
        logger.info(f"🎡 Broadcasting wheel spin start for equb {equb_id}")
        sio.emit('wheel_spin_start', data, room=room_name)

@sio.event
def wheel_spin_stop(sid, data):
    equb_id = data.get('equb_id')
    if equb_id:
        room_name = f"equb_{equb_id}"
        logger.info(f"🏁 Broadcasting wheel spin stop for equb {equb_id}")
        sio.emit('wheel_spin_stop', data, room=room_name)

@sio.event
def draw_completed(sid, data):
    equb_id = data.get('equb_id')
    if equb_id:
        room_name = f"equb_{equb_id}"
        logger.info(f"🏆 Broadcasting draw completed for equb {equb_id}")
        sio.emit('draw_completed', data, room=room_name)

# ==============================
# Start server
# ==============================
if __name__ == '__main__':
    port = int(os.environ.get('SOCKET_IO_PORT', 8000))
    logger.info(f"🚀 Starting Socket.IO Server on port {port} (no SSL)")
    eventlet.wsgi.server(eventlet.listen(('0.0.0.0', port)), app)
