from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.core.management.base import BaseCommand

from task_manager.models import Task, Worker

DEMO_USERNAME = "user"
MANAGERS_GROUP = "Managers"
MANAGER_PERMISSIONS = (
    "add_position",
    "change_position",
    "delete_position",
    "add_tasktype",
    "change_tasktype",
    "delete_tasktype",
    "add_tag",
    "change_tag",
    "delete_tag",
    "add_worker",
)


class Command(BaseCommand):
    help = (
        "Load demo data once (skipped if the database already has tasks) "
        "and make the demo user a member of the Managers group."
    )

    def handle(self, *args, **options) -> None:
        if Task.objects.exists():
            self.stdout.write("Demo data skipped: tasks already exist.")
        else:
            call_command(
                "loaddata", "demo_data.json", verbosity=options["verbosity"]
            )
            self.stdout.write(self.style.SUCCESS("Demo data loaded."))
        self.set_up_managers()

    def set_up_managers(self) -> None:
        managers, _ = Group.objects.get_or_create(name=MANAGERS_GROUP)
        managers.permissions.set(
            Permission.objects.filter(
                content_type__app_label="task_manager",
                codename__in=MANAGER_PERMISSIONS,
            )
        )
        demo_user = Worker.objects.filter(username=DEMO_USERNAME).first()
        if demo_user:
            demo_user.groups.add(managers)
        self.stdout.write(f"{MANAGERS_GROUP} group is ready.")
