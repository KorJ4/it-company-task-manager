import datetime
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.messages import get_messages
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from task_manager.models import Position, Tag, Task, TaskType
from task_manager.views import DASHBOARD_TASKS_LIMIT

TASK_LIST_URL = reverse("task_manager:task-list")


class PublicViewsTests(TestCase):
    def test_login_required(self) -> None:
        for name in (
            "index",
            "task-list",
            "worker-list",
            "position-list",
            "task-type-list",
            "tag-list",
        ):
            with self.subTest(name=name):
                response = self.client.get(reverse(f"task_manager:{name}"))
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("login"), response.url)


class PrivateViewsTests(TestCase):
    def setUp(self) -> None:
        self.user = get_user_model().objects.create_user(
            username="tester", password="Tester12345!"
        )
        self.client.force_login(self.user)
        self.task_type = TaskType.objects.create(name="Bug")
        self.deadline = datetime.date.today() + datetime.timedelta(days=2)

    def create_task(self, name: str, **kwargs) -> Task:
        return Task.objects.create(
            name=name,
            deadline=self.deadline,
            task_type=self.task_type,
            **kwargs,
        )

    def test_index_counts(self) -> None:
        self.create_task("Open").assignees.add(self.user)
        self.create_task("Closed", is_completed=True)
        response = self.client.get(reverse("task_manager:index"))
        self.assertEqual(response.context["num_tasks"], 2)
        self.assertEqual(response.context["num_active_tasks"], 1)
        self.assertEqual(response.context["num_completed_tasks"], 1)
        self.assertEqual(
            [task.name for task in response.context["my_tasks"]], ["Open"]
        )

    def test_index_counts_visits(self) -> None:
        for visit in range(1, 4):
            response = self.client.get(reverse("task_manager:index"))
            self.assertEqual(response.context["num_visits"], visit)

    def test_task_search(self) -> None:
        self.create_task("Fix login bug")
        self.create_task("Write docs")
        response = self.client.get(TASK_LIST_URL, {"query": "LOGIN"})
        self.assertEqual(
            [task.name for task in response.context["task_list"]],
            ["Fix login bug"],
        )
        self.assertEqual(
            response.context["search_form"].initial["query"], "LOGIN"
        )

    def test_worker_search_by_username(self) -> None:
        get_user_model().objects.create_user(
            username="alice", password="Alice12345!"
        )
        response = self.client.get(
            reverse("task_manager:worker-list"), {"query": "ali"}
        )
        self.assertEqual(
            [worker.username for worker in response.context["worker_list"]],
            ["alice"],
        )

    def test_simple_lists_search_by_name(self) -> None:
        Position.objects.create(name="Designer")
        Position.objects.create(name="Developer")
        Tag.objects.create(name="frontend")
        Tag.objects.create(name="backend")
        cases = (
            ("position-list", "position_list", "sign", ["Designer"]),
            ("tag-list", "tag_list", "front", ["frontend"]),
            ("task-type-list", "tasktype_list", "bu", ["Bug"]),
        )
        for name, context_name, query, expected in cases:
            with self.subTest(name=name):
                response = self.client.get(
                    reverse(f"task_manager:{name}"), {"query": query}
                )
                self.assertEqual(
                    [item.name for item in response.context[context_name]],
                    expected,
                )

    def test_pagination_keeps_search_query(self) -> None:
        for number in range(11):
            self.create_task(f"Task {number}")
        response = self.client.get(TASK_LIST_URL, {"query": "task"})
        self.assertContains(response, "?query=task&amp;page=2")

    def test_create_task(self) -> None:
        response = self.client.post(
            reverse("task_manager:task-create"),
            {
                "name": "New feature",
                "deadline": self.deadline,
                "priority": "urgent",
                "task_type": self.task_type.pk,
                "assignees": [self.user.pk],
            },
        )
        task = Task.objects.get(name="New feature")
        self.assertRedirects(response, task.get_absolute_url())
        self.assertIn(self.user, task.assignees.all())

    def grant(self, *codenames: str) -> None:
        self.user.user_permissions.add(
            *Permission.objects.filter(codename__in=codenames)
        )
        self.user = get_user_model().objects.get(pk=self.user.pk)
        self.client.force_login(self.user)

    def test_index_limits_my_tasks(self) -> None:
        for number in range(DASHBOARD_TASKS_LIMIT + 2):
            self.create_task(f"Mine {number}").assignees.add(self.user)
        response = self.client.get(reverse("task_manager:index"))
        self.assertEqual(
            len(response.context["my_tasks"]), DASHBOARD_TASKS_LIMIT
        )

    def test_toggle_completed(self) -> None:
        task = self.create_task("Toggle me")
        task.assignees.add(self.user)
        url = reverse("task_manager:task-toggle-completed", args=[task.pk])
        self.client.post(url)
        task.refresh_from_db()
        self.assertTrue(task.is_completed)
        self.client.post(url)
        task.refresh_from_db()
        self.assertFalse(task.is_completed)

    def test_toggle_assign(self) -> None:
        task = self.create_task("Help needed")
        url = reverse("task_manager:task-toggle-assign", args=[task.pk])
        self.client.post(url)
        self.assertIn(self.user, task.assignees.all())
        self.client.post(url)
        self.assertNotIn(self.user, task.assignees.all())

    def test_toggles_reject_get(self) -> None:
        task = self.create_task("Safe")
        for name in ("task-toggle-completed", "task-toggle-assign"):
            with self.subTest(name=name):
                response = self.client.get(
                    reverse(f"task_manager:{name}", args=[task.pk])
                )
                self.assertEqual(response.status_code, 405)

    def test_worker_detail_splits_tasks(self) -> None:
        self.create_task("Active").assignees.add(self.user)
        self.create_task("Finished", is_completed=True).assignees.add(
            self.user
        )
        response = self.client.get(self.user.get_absolute_url())
        self.assertEqual(
            [task.name for task in response.context["active_tasks"]],
            ["Active"],
        )
        self.assertEqual(
            [task.name for task in response.context["completed_tasks"]],
            ["Finished"],
        )

    def test_toggle_completed_only_for_assignees(self) -> None:
        task = self.create_task("Not mine")
        response = self.client.post(
            reverse("task_manager:task-toggle-completed", args=[task.pk])
        )
        self.assertEqual(response.status_code, 403)
        task.refresh_from_db()
        self.assertFalse(task.is_completed)
        self.assertNotContains(
            self.client.get(task.get_absolute_url()), "Mark as done"
        )

    def test_task_edit_and_delete_only_for_assignees(self) -> None:
        task = self.create_task("Not mine")
        for name in ("task-update", "task-delete"):
            with self.subTest(name=name):
                url = reverse(f"task_manager:{name}", args=[task.pk])
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(url).status_code, 403)
        self.assertTrue(Task.objects.filter(pk=task.pk).exists())

        task.assignees.add(self.user)
        response = self.client.post(
            reverse("task_manager:task-delete", args=[task.pk])
        )
        self.assertRedirects(response, TASK_LIST_URL)
        self.assertFalse(Task.objects.filter(pk=task.pk).exists())

    def test_task_permission_lets_non_assignee_edit(self) -> None:
        task = self.create_task("Not mine")
        self.grant("change_task")
        response = self.client.get(
            reverse("task_manager:task-update", args=[task.pk])
        )
        self.assertEqual(response.status_code, 200)

    def test_worker_can_edit_only_own_profile(self) -> None:
        other = get_user_model().objects.create_user(
            username="bob", password="Bob12345!"
        )
        for name in ("worker-update", "worker-delete"):
            with self.subTest(name=name):
                url = reverse(f"task_manager:{name}", args=[other.pk])
                self.assertEqual(self.client.post(url).status_code, 403)
        self.assertTrue(get_user_model().objects.filter(pk=other.pk).exists())
        response = self.client.get(
            reverse("task_manager:worker-update", args=[self.user.pk])
        )
        self.assertEqual(response.status_code, 200)

    def test_only_superuser_can_touch_superuser(self) -> None:
        admin = get_user_model().objects.create_superuser(
            username="admin", password="Admin12345!"
        )
        self.grant("change_worker", "delete_worker")
        for name in ("worker-update", "worker-delete"):
            with self.subTest(name=name):
                url = reverse(f"task_manager:{name}", args=[admin.pk])
                self.assertEqual(self.client.post(url).status_code, 403)

    def test_reference_data_needs_model_permissions(self) -> None:
        position = Position.objects.create(name="Intern")
        urls = (
            reverse("task_manager:worker-create"),
            reverse("task_manager:position-create"),
            reverse("task_manager:position-update", args=[position.pk]),
            reverse("task_manager:position-delete", args=[position.pk]),
            reverse("task_manager:task-type-create"),
            reverse("task_manager:task-type-delete", args=[self.task_type.pk]),
            reverse("task_manager:tag-create"),
        )
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 403)
        self.assertTrue(Position.objects.filter(pk=position.pk).exists())

    def test_delete_used_task_type_shows_message(self) -> None:
        self.create_task("Uses the type")
        self.grant("delete_tasktype")
        response = self.client.post(
            reverse("task_manager:task-type-delete", args=[self.task_type.pk]),
            follow=True,
        )
        self.assertRedirects(response, reverse("task_manager:task-type-list"))
        self.assertTrue(TaskType.objects.filter(pk=self.task_type.pk).exists())
        message = str(list(get_messages(response.wsgi_request))[0])
        self.assertIn("Can't delete task type Bug", message)
        self.assertContains(response, "Reassign or delete them first.")

    def test_load_demo_data_makes_demo_user_a_manager(self) -> None:
        call_command("load_demo_data", verbosity=0, stdout=StringIO())
        demo_user = get_user_model().objects.get(username="user")
        self.assertTrue(demo_user.has_perm("task_manager.add_tasktype"))
        self.assertFalse(demo_user.has_perm("task_manager.change_task"))

    def test_delete_position(self) -> None:
        self.grant("delete_position")
        position = Position.objects.create(name="Intern")
        response = self.client.post(
            reverse("task_manager:position-delete", args=[position.pk])
        )
        self.assertRedirects(response, reverse("task_manager:position-list"))
        self.assertFalse(Position.objects.filter(pk=position.pk).exists())
