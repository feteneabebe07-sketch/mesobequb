# equb/tests/test_automated_processes.py
from django.test import TestCase
from django.utils import timezone
from datetime import timedelta
from equb_app.models import Equb, Cycle, Payment, Draw, Payout, Membership, Transaction, Wallet,Notification
from equb_app.tasks import advance_equb_cycle, conduct_draw, process_payout, send_payment_reminders
from django.contrib.auth import get_user_model

User = get_user_model()

class AutomatedProcessesTests(TestCase):
    def setUp(self):
        # Create test user
        self.user = User.objects.create_user(
            email='test@example.com',
            full_name='Test User',
            password='testpass123'
        )
        
        # Create test equb
        self.equb = Equb.objects.create(
            name='Test Equb',
            description='Test equb for automated processes',
            contribution_amount=100.00,
            frequency='weekly',
            admin_user=self.user,
            start_date=timezone.now().date(),
            status='active',
            max_members=3,
            total_cycles=4,
            next_cycle_date=timezone.now() + timedelta(days=7)
        )
        
        # Create test members
        self.members = []
        for i in range(2):
            user = User.objects.create_user(
                email=f'member{i}@example.com',
                full_name=f'Member {i}',
                password='testpass123'
            )
            membership = Membership.objects.create(
                user=user,
                equb=self.equb,
                status='active',
                role='member'
            )
            self.members.append(membership)
        
        # Add admin as member
        self.admin_membership = Membership.objects.create(
            user=self.user,
            equb=self.equb,
            status='active',
            role='admin'
        )
        self.members.append(self.admin_membership)
        
        # Create wallets for all users
        for user in [self.user] + [m.user for m in self.members]:
            Wallet.objects.get_or_create(user=user, defaults={'balance': 1000.00, 'currency': 'Birr'})
    
    def test_cycle_advancement(self):
        """Test that cycles advance correctly when all payments are completed"""
        initial_cycle = self.equb.current_cycle
        
        # Create a cycle and mark all payments as completed
        cycle = Cycle.objects.create(
            equb=self.equb,
            cycle_number=initial_cycle,
            start_date=timezone.now() - timedelta(days=7),
            status='active',
            total_collected=300.00  # 3 members * 100.00
        )
        
        for membership in self.members:
            Payment.objects.create(
                membership=membership,
                cycle=cycle,
                amount=self.equb.contribution_amount,
                status='completed',
                due_date=timezone.now() + timedelta(days=2)
            )
        
        # Advance the cycle
        advance_equb_cycle(str(self.equb.id))
        
        # Refresh from database
        self.equb.refresh_from_db()
        
        # Check that cycle advanced
        self.assertEqual(self.equb.current_cycle, initial_cycle + 1)
        
        # Check that a new cycle was created
        new_cycle = Cycle.objects.filter(equb=self.equb, cycle_number=self.equb.current_cycle).first()
        self.assertIsNotNone(new_cycle)
        
        # Check that payments were created for the new cycle
        new_payments = Payment.objects.filter(cycle=new_cycle)
        self.assertEqual(new_payments.count(), len(self.members))
    
    def test_draw_execution(self):
        """Test that draws are executed correctly"""
        # Create a completed cycle
        cycle = Cycle.objects.create(
            equb=self.equb,
            cycle_number=1,
            start_date=timezone.now() - timedelta(days=7),
            status='completed',
            total_collected=300.00
        )
        
        # Execute the draw
        conduct_draw(str(cycle.id))
        
        # Check that a draw was created
        draw = Draw.objects.filter(cycle=cycle).first()
        self.assertIsNotNone(draw)
        
        # Check that a winner was selected
        self.assertIsNotNone(draw.winner)
        
        # Check that a payout was created
        payout = Payout.objects.filter(draw=draw).first()
        self.assertIsNotNone(payout)
        
        # Check that the winner was marked as having received a payout
        winner_membership = Membership.objects.get(user=draw.winner, equb=self.equb)
        self.assertTrue(winner_membership.has_received_payout)
    
    def test_payout_processing(self):
        """Test that payouts are processed correctly"""
        # Create a completed cycle and draw
        cycle = Cycle.objects.create(
            equb=self.equb,
            cycle_number=1,
            start_date=timezone.now() - timedelta(days=7),
            status='completed',
            total_collected=300.00
        )
        
        draw = Draw.objects.create(
            cycle=cycle,
            draw_date=timezone.now(),
            amount=300.00,
            status='completed',
            winner=self.members[0].user
        )
        
        payout = Payout.objects.create(
            draw=draw,
            recipient=self.members[0],
            amount=300.00,
            status='pending'
        )
        
        # Get initial wallet balance
        initial_balance = self.members[0].user.wallet.balance
        
        # Process the payout
        process_payout(str(payout.id))
        
        # Refresh from database
        payout.refresh_from_db()
        
        # Check that payout was processed
        self.assertEqual(payout.status, 'processed')
        self.assertIsNotNone(payout.processed_date)
        
        # Check that a transaction was created
        self.assertIsNotNone(payout.transaction)
        self.assertEqual(payout.transaction.type, 'payout')
        self.assertEqual(payout.transaction.amount, 300.00)
        
        # Check that recipient's wallet was updated
        wallet = Wallet.objects.get(user=self.members[0].user)
        self.assertEqual(wallet.balance, initial_balance + 300.00)
    
    def test_payment_reminders(self):
        """Test that payment reminders are sent correctly"""
        # Create a cycle
        cycle = Cycle.objects.create(
            equb=self.equb,
            cycle_number=1,
            start_date=timezone.now(),
            status='active',
            total_collected=0.00
        )
        
        # Create a payment with due date in the past
        payment = Payment.objects.create(
            membership=self.members[0],
            cycle=cycle,
            amount=100.00,
            due_date=timezone.now() - timedelta(days=1),
            status='pending'
        )
        
        # Get initial notification count
        initial_notification_count = Notification.objects.filter(
            user=self.members[0].user,
            type='reminder'
        ).count()
        
        # Send payment reminders
        send_payment_reminders()
        
        # Check that a notification was created
        final_notification_count = Notification.objects.filter(
            user=self.members[0].user,
            type='reminder'
        ).count()
        
        self.assertEqual(final_notification_count, initial_notification_count + 1)