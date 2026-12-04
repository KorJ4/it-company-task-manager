from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import (
    LoginRequiredMixin,
    PermissionRequiredMixin,
    UserPassesTestMixin,
)
from django.core.exceptions import PermissionDenied
from django.db.models import ProtectedError, QuerySet
from django.forms import Form
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import generic
from django.views.decorators.http import require_POST

from task_manager.forms import (
    SearchForm,
    TaskForm,
    WorkerCreationForm,
    WorkerUpdateForm,
)
from task_manager.models import Position, Tag, Task, TaskType, Worker

DASHBOARD_TASKS_LIMIT = 5


class ModelNameMixin:
    """Adds a human-readable model name for the shared templates."""

    def get_context_data(self, **kwargs) -> dict:
        context = super().get_context_data(**kwargs)
        context["model_name"] = self.model._meta.verbose_name
        return context


class SearchListMixin:
    """Filters a ListView by the ``?query=`` GET parameter."""

    search_lookup = "name__icontains"

    def get_queryset(self) -> QuerySet:
        queryset = super().get_queryset()
        form = SearchForm(self.request.GET)
        if form.is_valid() and form.cleaned_data["query"]:
            return queryset.filter(
                **{self.search_lookup: form.cleaned_data["query"]}
            )
        return queryset

    def get_context_data(self, **kwargs) -> dict:
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get("query", "")
        context["search_form"] = SearchForm(initial={"query": query})
        return context


class FormPageMixin(LoginRequiredMixin, ModelNameMixin):
    template_name = "task_manager/form.html"


class DeletePageMixin(LoginRequiredMixin, ModelNameMixin):
    template_name = "task_manager/confirm_delete.html"

    def form_valid(self, form: Form) -> HttpResponse:
        try:
            return super().form_valid(form)
        except ProtectedError as error:
            messages.error(
                self.request,
                f"Can't delete {self.model._meta.verbose_name} "
                f"{self.object}: it is still used by "
                f"{len(error.protected_objects)} record(s). "
                "Reassign or delete them first.",
            )
            return redirect(self.get_success_url())


class ModelPermissionMixin(PermissionRequiredMixin):
    """Requires the Django model permission for the view's action.

    Set ``permission_action`` to "add", "change" or "delete".
    """

    permission_action = ""

    def get_permission_required(self) -> tuple[str, ...]:
        opts = self.model._meta
        codename = f"{self.permission_action}_{opts.model_name}"
        return (f"{opts.app_label}.{codename}",)


class ObjectPermissionMixin(UserPassesTestMixin):
    """Asks the object itself whether the user may change or delete it.

    Set ``permission_action`` to "change" or "delete".
    """

    permission_action = ""

    def test_func(self) -> bool:
        return self.get_object().can_be_managed_by(
            self.request.user, self.permission_action
        )


@login_required
def index(request: HttpRequest) -> HttpResponse:
    num_visits = request.session.get("num_visits", 0) + 1
    request.session["num_visits"] = num_visits
    my_tasks = (
        request.user.tasks.filter(is_completed=False)
        .select_related("task_type")
        .order_by("deadline")[:DASHBOARD_TASKS_LIMIT]
    )
    context = {
        "num_tasks": Task.objects.count(),
        "num_active_tasks": Task.objects.filter(is_completed=False).count(),
        "num_completed_tasks": Task.objects.filter(is_completed=True).count(),
        "num_workers": Worker.objects.count(),
        "my_tasks": my_tasks,
        "num_visits": num_visits,
    }
    return render(request, "task_manager/index.html", context=context)


class TaskListView(
    LoginRequiredMixin, SearchListMixin, generic.ListView
):
    model = Task
    paginate_by = 10
    queryset = Task.objects.select_related("task_type").prefetch_related(
        "tags"
    )


class TaskDetailView(LoginRequiredMixin, generic.DetailView):
    model = Task
    queryset = Task.objects.select_related("task_type").prefetch_related(
        "assignees__position", "tags"
    )

    def get_context_data(self, **kwargs) -> dict:
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context["is_assignee"] = self.object.assignees.filter(
            pk=user.pk
        ).exists()
        context["can_change"] = self.object.can_be_managed_by(user, "change")
        context["can_delete"] = self.object.can_be_managed_by(user, "delete")
        return context


class WorkerListView(
    LoginRequiredMixin, SearchListMixin, generic.ListView
):
    model = Worker
    search_lookup = "username__icontains"
    paginate_by = 10
    queryset = Worker.objects.select_related("position")


class WorkerDetailView(LoginRequiredMixin, generic.DetailView):
    model = Worker
    queryset = Worker.objects.select_related("position")

    def get_context_data(self, **kwargs) -> dict:
        context = super().get_context_data(**kwargs)
        tasks = self.object.tasks.select_related("task_type")
        context["active_tasks"] = tasks.filter(is_completed=False)
        context["completed_tasks"] = tasks.filter(is_completed=True)
        user = self.request.user
        context["can_change"] = self.object.can_be_managed_by(user, "change")
        context["can_delete"] = self.object.can_be_managed_by(user, "delete")
        return context


class PositionListView(
    LoginRequiredMixin, SearchListMixin, generic.ListView
):
    model = Position
    paginate_by = 10


class TaskTypeListView(
    LoginRequiredMixin, SearchListMixin, generic.ListView
):
    model = TaskType
    paginate_by = 10


class TagListView(
    LoginRequiredMixin, SearchListMixin, generic.ListView
):
    model = Tag
    paginate_by = 10


class TaskCreateView(FormPageMixin, generic.CreateView):
    model = Task
    form_class = TaskForm


class TaskUpdateView(
    ObjectPermissionMixin, FormPageMixin, generic.UpdateView
):
    model = Task
    permission_action = "change"
    form_class = TaskForm


class TaskDeleteView(
    ObjectPermissionMixin, DeletePageMixin, generic.DeleteView
):
    model = Task
    permission_action = "delete"
    success_url = reverse_lazy("task_manager:task-list")


class WorkerCreateView(
    ModelPermissionMixin, FormPageMixin, generic.CreateView
):
    model = Worker
    permission_action = "add"
    form_class = WorkerCreationForm


class WorkerUpdateView(
    ObjectPermissionMixin, FormPageMixin, generic.UpdateView
):
    model = Worker
    permission_action = "change"
    form_class = WorkerUpdateForm


class WorkerDeleteView(
    ObjectPermissionMixin, DeletePageMixin, generic.DeleteView
):
    model = Worker
    permission_action = "delete"
    success_url = reverse_lazy("task_manager:worker-list")


class PositionCreateView(
    ModelPermissionMixin, FormPageMixin, generic.CreateView
):
    model = Position
    permission_action = "add"
    fields = "__all__"
    success_url = reverse_lazy("task_manager:position-list")


class PositionUpdateView(
    ModelPermissionMixin, FormPageMixin, generic.UpdateView
):
    model = Position
    permission_action = "change"
    fields = "__all__"
    success_url = reverse_lazy("task_manager:position-list")


class PositionDeleteView(
    ModelPermissionMixin, DeletePageMixin, generic.DeleteView
):
    model = Position
    permission_action = "delete"
    success_url = reverse_lazy("task_manager:position-list")


class TaskTypeCreateView(
    ModelPermissionMixin, FormPageMixin, generic.CreateView
):
    model = TaskType
    permission_action = "add"
    fields = "__all__"
    success_url = reverse_lazy("task_manager:task-type-list")


class TaskTypeUpdateView(
    ModelPermissionMixin, FormPageMixin, generic.UpdateView
):
    model = TaskType
    permission_action = "change"
    fields = "__all__"
    success_url = reverse_lazy("task_manager:task-type-list")


class TaskTypeDeleteView(
    ModelPermissionMixin, DeletePageMixin, generic.DeleteView
):
    model = TaskType
    permission_action = "delete"
    success_url = reverse_lazy("task_manager:task-type-list")


class TagCreateView(
    ModelPermissionMixin, FormPageMixin, generic.CreateView
):
    model = Tag
    permission_action = "add"
    fields = "__all__"
    success_url = reverse_lazy("task_manager:tag-list")


class TagUpdateView(
    ModelPermissionMixin, FormPageMixin, generic.UpdateView
):
    model = Tag
    permission_action = "change"
    fields = "__all__"
    success_url = reverse_lazy("task_manager:tag-list")


class TagDeleteView(
    ModelPermissionMixin, DeletePageMixin, generic.DeleteView
):
    model = Tag
    permission_action = "delete"
    success_url = reverse_lazy("task_manager:tag-list")


@login_required
@require_POST
def toggle_task_completed(request: HttpRequest, pk: int) -> HttpResponse:
    task = get_object_or_404(Task, pk=pk)
    if not task.assignees.filter(pk=request.user.pk).exists():
        raise PermissionDenied("Only assignees can complete this task.")
    task.is_completed = not task.is_completed
    task.save(update_fields=["is_completed"])
    return redirect(task.get_absolute_url())


@login_required
@require_POST
def toggle_assign_to_task(request: HttpRequest, pk: int) -> HttpResponse:
    task = get_object_or_404(Task, pk=pk)
    if task.assignees.filter(pk=request.user.pk).exists():
        task.assignees.remove(request.user)
    else:
        task.assignees.add(request.user)
    return redirect(task.get_absolute_url())
