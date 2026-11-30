from django.contrib import admin

from .models import Ticket, TicketComment, TicketEvent


class TicketCommentInline(admin.TabularInline):
    model = TicketComment
    extra = 0
    readonly_fields = ["author", "body", "is_internal", "created_at"]
    can_delete = False


class TicketEventInline(admin.TabularInline):
    model = TicketEvent
    extra = 0
    readonly_fields = ["field", "old_value", "new_value", "actor", "created_at"]
    can_delete = False


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    # Read-mostly view: changes should go through the API so the rules
    # (status flow, SLA pausing, history) are always applied.
    list_display = ["reference", "title", "status", "priority", "requester", "assignee",
                    "sla_due_at"]
    list_filter = ["status", "priority", "category", "source"]
    search_fields = ["title", "description"]
    readonly_fields = [f.name for f in Ticket._meta.fields]
    inlines = [TicketCommentInline, TicketEventInline]

    def has_add_permission(self, request):
        return False
