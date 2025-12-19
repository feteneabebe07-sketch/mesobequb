import os
import socketio
import logging
import threading

logger = logging.getLogger(__name__)

class SocketIOClient:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if not cls._instance:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def _init(self):
        if self._initialized:
            return

        self.server_url = os.getenv("SOCKET_IO_URL")
        self.sio = socketio.Client(reconnection=True)
        self.connected = False

        @self.sio.event
        def connect():
            self.connected = True
            logger.info("✅ Socket.IO connected")

        @self.sio.event
        def disconnect():
            self.connected = False
            logger.warning("❌ Socket.IO disconnected")

        self._initialized = True

    def connect(self):
        if not self.server_url:
            return False

        self._init()

        try:
            if not self.connected:
                self.sio.connect(self.server_url)
            return True
        except Exception as e:
            logger.warning(f"Socket.IO unavailable: {e}")
            return False

    def emit(self, event, data):
        if self.connect():
            try:
                self.sio.emit(event, data)
                return True
            except Exception as e:
                logger.error(f"Emit failed: {e}")
        return False

socket_client = SocketIOClient()

# ==============================
# DRAW EVENT EMITTERS
# ==============================

def emit_equb_initial_data(equb_id):
    """Emit initial equb data including all members and eligible members - FOR ACTIVE AND FORMING EQUBS"""
    try:
        equb = Equb.objects.get(id=equb_id)
        
        # Emit data for both active AND forming equbs
        if equb.status not in ['active', 'forming']:
            logger.info(f"⏸️  Equb {equb_id} is not active or forming (status: {equb.status}), skipping initial data emission")
            return False
        
        current_cycle = None
        eligible_members = []
        
        # Only get current cycle for active equbs
        if equb.status == 'active':
            current_cycle = equb.cycles.filter(
                round_number=equb.current_round,
                status='active'
            ).first()
        
        # Get all active members
        all_members = Membership.objects.filter(
            equb=equb,
            status='active'
        ).select_related('user')
        
        members_data = []
        for membership in all_members:
            members_data.append({
                'id': str(membership.id),
                'name': membership.user.full_name,
                'has_won': membership.has_won,
                'win_round': membership.win_round,
                'join_date': membership.join_date.isoformat()
            })
        
        # Get eligible members (only for active equbs)
        if current_cycle:
            eligible_memberships = current_cycle.get_eligible_members()
            eligible_members = [m.user.full_name for m in eligible_memberships]
        
        # Get non-winning members (haven't won yet, regardless of payment status)
        # For forming equbs, all members are non-winning
        non_winning_members = Membership.objects.filter(
            equb=equb,
            status='active',
            has_won=False
        ).select_related('user')
        
        non_winning_members_data = []
        for membership in non_winning_members:
            non_winning_members_data.append({
                'id': str(membership.id),
                'name': membership.user.full_name,
                'join_date': membership.join_date.isoformat()
            })
        
        data = {
            'equb_id': str(equb_id),
            'equb_name': equb.name_en,
            'equb_status': equb.status,  # Include status in the data
            'current_round': equb.current_round if equb.status == 'active' else 0,
            'all_members': members_data,
            'eligible_members': eligible_members,
            'non_winning_members': non_winning_members_data,
            'next_draw_date': equb.next_draw_date.isoformat() if equb.next_draw_date else None,
            'timestamp': timezone.now().isoformat()
        }
        
        return socket_client.emit_draw_event('equb_initial_data', data)
    except Equb.DoesNotExist:
        logger.error(f"Equb {equb_id} not found")
        return False

def emit_weekly_winners(equb_id, participants, winners):
    """
    Emit weekly winners list for daily equbs.
    This triggers the frontend to run 7 wheel spins automatically.
    """
    try:
        data = {
            'equb_id': str(equb_id),
            'participants': participants,     # list of all eligible member names
            'winners': winners,               # list of 7 winner names
            'timestamp': timezone.now().isoformat()
        }

        logger.info(f"📢 Emitting weekly winners for equb {equb_id}: {winners}")
        return socket_client.emit_draw_event('weekly_winners', data)

    except Exception as e:
        logger.error(f"❌ Error emitting weekly winners for equb {equb_id}: {e}")
        return False

def emit_equb_countdown(equb_id, next_draw_date):
    """Emit countdown to next draw"""
    return socket_client.emit_draw_event('equb_countdown', {
        'equb_id': str(equb_id),
        'next_draw_date': next_draw_date.isoformat() if next_draw_date else None,
        'timestamp': timezone.now().isoformat()
    })

def emit_draw_started(equb_id, draw_id=None):
    """Emit draw started event"""
    return socket_client.emit_draw_event('draw_started', {
        'equb_id': str(equb_id),
        'draw_id': str(draw_id) if draw_id else None,
        'timestamp': timezone.now().isoformat()
    })

def emit_draw_completed(equb_id, winner_name, amount, round_number, draw_id=None):
    """Emit draw completed event"""
    return socket_client.emit_draw_event('draw_completed', {
        'equb_id': str(equb_id),
        'winner_name': winner_name,
        'amount': float(amount),
        'round_number': round_number,
        'draw_id': str(draw_id) if draw_id else None,
        'timestamp': timezone.now().isoformat()
    })

def emit_wheel_spin_start(equb_id, participants, winner_name):
    """Emit wheel spin start with participant names and predetermined winner"""
    return socket_client.emit_draw_event('wheel_spin_start', {
        'equb_id': str(equb_id),
        'participants': participants,
        'winner_name': winner_name,  
        'timestamp': timezone.now().isoformat()
    })

def emit_wheel_spin_stop(equb_id, winner_name):
    """Emit wheel spin stop with winner"""
    return socket_client.emit_draw_event('wheel_spin_stop', {
        'equb_id': str(equb_id),
        'winner_name': winner_name,
        'timestamp': timezone.now().isoformat()
    })

# ==============================
# CORE DRAW TASKS
# ==============================

@shared_task
def process_draws():
    """Process scheduled draws with real-time events"""
    logger.info("🔄 Processing scheduled draws...")

    now = timezone.now()
    processed_count = 0

    due_equbs = Equb.objects.filter(
        next_draw_date__lte=now,
        status='active'
    )

    for equb in due_equbs:
        try:
            logger.info(f"🎰 Processing draw for equb: {equb.name_en}")

            current_cycle = equb.cycles.filter(
                round_number=equb.current_round,
                status='active'
            ).first()

            if not current_cycle:
                logger.warning(f"❌ No active cycle found for {equb.name_en}")
                continue

            # Emit draw started
            emit_draw_started(str(equb.id))

            # Get eligible members
            eligible_members = current_cycle.get_eligible_members()
            participant_names = [m.user.full_name for m in eligible_members]

            if not participant_names:
                logger.warning(f"❌ No eligible members for {equb.name_en}")
                continue

            # ============================================================
            # DAILY EQUB HANDLING — 7 WINNERS
            # ============================================================
            if equb.frequency == "daily":
                logger.info("📅 DAILY EQUB detected — expecting 7 winners")

                draw_results = current_cycle.conduct_draw()

                if not draw_results:
                    logger.warning(f"❌ No draw executed for {equb.name_en}")
                    continue

                # draw_results is a LIST of Draw objects
                winner_names = [d.winner_user.full_name for d in draw_results]

                logger.info(f"🎉 DAILY EQUB winners: {winner_names}")

                # Emit weekly_winners (7 winners)
                emit_weekly_winners(
                    equb_id=str(equb.id),
                    participants=participant_names,
                    winners=winner_names
                )

                # Update countdown for next draw
                if equb.next_draw_date:
                    emit_equb_countdown(str(equb.id), equb.next_draw_date)

                processed_count += 1
                continue

            # ============================================================
            # WEEKLY / MONTHLY EQUB — SINGLE WINNER (existing logic)
            # ============================================================
            logger.info("📅 NORMAL EQUB (weekly/monthly) — single winner mode")

            draw = current_cycle.conduct_draw()
            if not draw:
                logger.warning(f"❌ Draw not executed for {equb.name_en}")
                continue

            processed_count += 1
            winner_name = draw.winner_user.full_name

            # Start wheel spin
            emit_wheel_spin_start(str(equb.id), participant_names, winner_name)

            # Simulated wheel spin duration
            import time
            time.sleep(5)

            # Emit draw completed
            emit_draw_completed(
                str(equb.id),
                winner_name,
                draw.amount,
                current_cycle.round_number,
                str(draw.id)
            )

            # Update countdown
            if equb.next_draw_date:
                emit_equb_countdown(str(equb.id), equb.next_draw_date)

            logger.info(f"🏆 Draw complete for {equb.name_en}: {winner_name}")

        except Exception as e:
            logger.error(f"💥 Error processing draw for equb {equb.id}: {e}")

    logger.info(f"🎯 Processed {processed_count} draws")
    return f"Processed {processed_count} draws"


def notify_draw_result(draw):
    """Notify all members about draw result in their preferred languages"""
    try:
        equb = draw.cycle.equb
        winner_name = draw.winner_user.full_name
        amount = draw.amount
        round_number = draw.cycle.round_number
        equb_name = equb.name_en  # Use English name as base
        
        # Multi-language messages
        message_en = f"🎉 Draw completed! {winner_name} won {amount} ETB in {equb_name} - Round {round_number}"
        message_am = f"🎉 ዕጣ ተጠናቅቋል! {winner_name} {amount} ብር በ{equb_name} አሸነፈ - ሳጥን {round_number}"
        message_or = f"🎉 Tiraa xumurame! {winner_name} {amount} ETB {equb_name} irratti moo'e - Round {round_number}"
        message_ti = f"🎉 ዕጣጣ ተወዲኣ! {winner_name} {amount} ብር ኣብ {equb_name} ተዓዊታ - ዓጸብ {round_number}"
        
        # Get all active members
        active_memberships = equb.memberships.filter(status='active').select_related('user')
        
        # Send notifications in each user's preferred language
        for membership in active_memberships:
            try:
                NotificationService.create_multi_language_notification(
                    user=membership.user,
                    message_en=message_en,
                    message_am=message_am,
                    message_or=message_or,
                    message_ti=message_ti,
                    notif_type='draw',
                    channel='app',  # Or 'both' if you want SMS too
                    related_equb=equb,
                    related_cycle=draw.cycle,
                    related_draw=draw
                )
            except Exception as e:
                logger.error(f"Error notifying {membership.user.email}: {e}")
                
        logger.info(f"Draw result notifications sent for equb {equb_name}, round {round_number}")
                
    except Exception as e:
        logger.error(f"Error in notify_draw_result: {e}")

@shared_task
def send_initial_equb_data(equb_id):
    """Send initial equb data to connected clients - FOR ACTIVE AND FORMING EQUBS"""
    try:
        equb = Equb.objects.get(id=equb_id)
        if equb.status not in ['active', 'forming']:
            logger.info(f"⏸️  Equb {equb_id} is not active or forming (status: {equb.status}), skipping initial data")
            return False
        return emit_equb_initial_data(str(equb_id))
    except Equb.DoesNotExist:
        logger.error(f"Equb {equb_id} not found")
        return False

@shared_task
def update_countdowns():
    """Update countdowns for all active equbs"""
    logger.info("⏰ Updating equb countdowns...")
    
    active_equbs = Equb.objects.filter(status='active')
    count = 0
    
    for equb in active_equbs:
        if equb.next_draw_date:
            emit_equb_countdown(str(equb.id), equb.next_draw_date)
            count += 1

    logger.info(f"🔄 Updated {count} equb countdowns")
    return f"Updated {count} countdowns"

@shared_task
def test_socket_connection():
    """Test Socket.IO connection and events"""
    logger.info("🧪 Testing Socket.IO connection...")
    
    try:
        # Test all event types
        test_equb_id = "00000000-0000-0000-0000-000000000001"  # Test UUID
        test_draw_id = "00000000-0000-0000-0000-000000000002"  # Test UUID
        test_time = timezone.now() + timedelta(hours=24)
        
        emit_equb_countdown(test_equb_id, test_time)
        emit_draw_started(test_equb_id, test_draw_id)
        emit_wheel_spin_start(test_equb_id, ["User1", "User2", "User3"], "Test Winner")
        emit_wheel_spin_stop(test_equb_id, "Test Winner")
        emit_draw_completed(test_equb_id, "Test Winner", 5000.00, 1, test_draw_id)
        
        logger.info("✅ Socket.IO test completed")
        return "Socket.IO test completed"
    except Exception as e:
        logger.error(f"❌ Socket.IO test failed: {e}")
        return f"Socket.IO test failed - {e}"

@shared_task
def send_payment_reminders():
    """Send payment reminders for current round - with 2-day notice before draw"""
    logger.info("💰 Sending payment reminders (2-day notice)...")
    
    now = timezone.now()
    reminder_count = 0
    
    # Get all active equbs with draws happening in the next 2-3 days
    # This gives members 2 days notice to make payments
    two_days_later = now + timedelta(days=2)
    three_days_later = now + timedelta(days=3)
    
    equbs_needing_payments = Equb.objects.filter(
        status='active',
        next_draw_date__range=(two_days_later, three_days_later)
    )
    
    for equb in equbs_needing_payments:
        try:
            current_round = equb.current_round
            draw_date = equb.next_draw_date
            days_until_draw = (draw_date - now).days
            
            # Get all active members who haven't paid for the current round
            unpaid_members = Membership.objects.filter(
                equb=equb,
                status='active',
                has_won=False,
                is_robot=False
            ).exclude(
                # Exclude members who have already paid for current round
                payment__round_number=current_round,
                payment__status='completed'
            ).select_related('user')
            
            for membership in unpaid_members:
                try:
                    user = membership.user
                    equb_name = equb.name_en
                    amount = equb.contribution_amount
                    draw_time_str = draw_date.strftime('%Y-%m-%d at %H:%M')
                    
                    # Multi-language reminder messages with 2-day notice
                    message_en = f"💰 PAYMENT DUE: Please pay {amount} ETB for {equb_name} - Round {current_round}. Payment is due in {days_until_draw} days (before {draw_time_str})."
                    message_am = f"💰 ክፍያ የሚውል: እባክዎ ለ{equb_name} - ሳጥን {current_round} {amount} ብር ይክፈሉ። ክፍያው በ{days_until_draw} ቀናት ውስጥ ይጠናቀቃል (ከ{draw_time_str} በፊት)።"
                    message_or = f"💰 Kaffaltii barbaachisaa: Mee {equb_name} - Round {current_round} {amount} ETB kaffala. Kaffaltiin guyyoota {days_until_draw} keessatti xumurama ({draw_time_str} dura)."
                    message_ti = f"💰 ክፍሊት የግድ: በጃኹም ን{equb_name} - ዓጸብ {current_round} {amount} ብር ክፍልዉ። እቲ ክፍሊት ኣብ {days_until_draw} መዓልቲ ክፍለል ኣለዎ ({draw_time_str} ቅድሚ)።"
                    
                    # Create notification
                    NotificationService.create_multi_language_notification(
                        user=user,
                        message_en=message_en,
                        message_am=message_am,
                        message_or=message_or,
                        message_ti=message_ti,
                        notif_type='reminder',
                        channel='both',
                        related_equb=equb
                    )
                    
                    reminder_count += 1
                    logger.info(f"💰 Sent {days_until_draw}-day payment reminder to {user.full_name} for {equb_name} Round {current_round}")
                    
                except Exception as e:
                    logger.error(f"Error sending payment reminder to {membership.user.email}: {e}")
                    
        except Exception as e:
            logger.error(f"Error processing equb {equb.id} for payment reminders: {e}")
    
    logger.info(f"💰 Sent {reminder_count} payment reminders with 2-day notice")
    return f"Sent {reminder_count} payment reminders"

@shared_task
def check_equb_activation():
    """Check and activate equbs that reached member limit"""
    logger.info("🔍 Checking equb activation...")
    
    forming_equbs = Equb.objects.filter(status='forming')
    activated_count = 0
    
    for equb in forming_equbs:
        try:
            if equb.activate_equb():
                activated_count += 1
                logger.info(f"✅ Activated equb: {equb.name_en}")
                
                # Notify members
                for membership in equb.memberships.filter(status='active'):
                    NotificationService.create(
                        user=membership.user,
                        message=f"🎉 {equb.name_en} is now active! First draw on {equb.next_draw_date.strftime('%Y-%m-%d %H:%M')}",
                        notif_type='info',
                        related_equb=equb
                    )
                    
        except Exception as e:
            logger.error(f"Error activating equb {equb.id}: {e}")

    logger.info(f"🚀 Activated {activated_count} equbs")
    return f"Activated {activated_count} equbs"
