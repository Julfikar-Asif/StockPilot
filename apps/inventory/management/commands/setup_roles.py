from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand

from apps.roles import MANAGER_GROUP, STAFF_GROUP


class Command(BaseCommand):
    help = "Create the StockPilot Manager and Staff groups."

    def handle(self, *args, **options):
        for group_name in (MANAGER_GROUP, STAFF_GROUP):
            Group.objects.get_or_create(name=group_name)
        self.stdout.write(self.style.SUCCESS("Manager and Staff groups are ready."))
