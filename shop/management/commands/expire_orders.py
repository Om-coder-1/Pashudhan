from django.core.management.base import BaseCommand
from shop.reservations import expire_orders


class Command(BaseCommand):
    help='Release expired unconfirmed stock reservations.'
    def handle(self,**options):
        self.stdout.write(f'Expired orders: {expire_orders()}')
