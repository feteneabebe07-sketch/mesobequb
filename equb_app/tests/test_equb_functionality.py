# equb/tests/test_equb_functionality.py
from django.test import TestCase
from django.utils import timezone
from equb_app.models import Equb, Cycle, Payment, Draw, Payout, Membership
from equb_app.tasks import advance_equb_cycle, conduct_draw, process_payout
from django.contrib.auth import get_user_model

User = get_user_model()

class EqubFunctionalityTests(TestCase):
    def setUp(self):
        # Create test data
        self.user = User.objects.create_user(
            email='test@example.com',
            full_name='Test User',
            password='testpass123'
        )
        
        self.equb = Equb.objects.create(
            name='Test Equb',
            description='Test equb for functionality testing',
            contribution_amount=100.00,
            frequency='weekly',
            admin_user=self.user,
            start_date=timezone.now().date(),
            status='active',
            max_members=5,
            total_cycles=4,
            next_cycle_date=timezone.now() + timezone.timedelta(days=7)
        )
        
        # Add members
        self.members = []
        for i in range(3):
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
    
    def test_cycle_advancement(self):
        """Test that cycles advance correctly"""
        initial_cycle_count = Cycle.objects.filter(equb=self.equb).count()
        
        # Create a cycle and mark all payments as completed
        cycle = Cycle.objects.create(
            equb=self.equb,
            cycle_number=self.equb.current_cycle,
            start_date=timezone.now() - timezone.timedelta(days=7),
            status='active',
            total_collected=400.00  # 4 members * 100.00
        )
        
        for membership in self.members:
            Payment.objects.create(
                membership=membership,
                cycle=cycle,
                amount=self.equb.contribution_amount,
                status='completed',
                due_date=timezone.now() + timezone.timedelta(days=2)
            )
        
        # Advance the cycle
        advance_equb_cycle(str(self.equb.id))
        
        # Refresh from database
        self.equb.refresh_from_db()
        
        # Check that cycle advanced
        self.assertEqual(self.equb.current_cycle, 2)
        self.assertEqual(Cycle.objects.filter(equb=self.equb).count(), initial_cycle_count + 1)
    
    def test_draw_conducting(self):
        """Test that draws are conducted correctly"""
        # Create a completed cycle
        cycle = Cycle.objects.create(
            equb=self.equb,
            cycle_number=1,
            start_date=timezone.now() - timezone.timedelta(days=7),
            status='completed',
            total_collected=400.00
        )
        
        # Conduct a draw
        conduct_draw(str(cycle.id))
        
        # Check that a draw was created
        self.assertTrue(Draw.objects.filter(cycle=cycle).exists())
        
        draw = Draw.objects.get(cycle=cycle)
        
        # Check that a payout was created
        self.assertTrue(Payout.objects.filter(draw=draw).exists())
        
        # Check that a member was marked as having received payout
        payout = Payout.objects.get(draw=draw)
        self.assertTrue(payout.recipient.has_received_payout)
    
    def test_payout_processing(self):
        """Test that payouts are processed correctly"""
        # Create a completed cycle and draw
        cycle = Cycle.objects.create(
            equb=self.equb,
            cycle_number=1,
            start_date=timezone.now() - timezone.timedelta(days=7),
            status='completed',
            total_collected=400.00
        )
        
        draw = Draw.objects.create(
            cycle=cycle,
            draw_date=timezone.now(),
            amount=400.00,
            status='completed',
            winner=self.members[0].user
        )
        
        payout = Payout.objects.create(
            draw=draw,
            recipient=self.members[0],
            amount=400.00,
            status='pending'
        )
        
        # Process the payout
        process_payout(str(payout.id))
        
        # Refresh from database
        payout.refresh_from_db()
        
        # Check that payout was processed
        self.assertEqual(payout.status, 'processed')
        self.assertIsNotNone(payout.processed_date)
        
        # Check that a transaction was created
        self.assertIsNotNone(payout.transaction)
        
        # Check that recipient's wallet was updated
        wallet = payout.recipient.user.wallet
        self.assertEqual(wallet.balance, 400.00)  # Assuming starting balance was 0