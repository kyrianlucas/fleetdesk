"""
Pagination for lists that grow without limit (tickets, devices).

Without it, /api/tickets/ returned EVERY ticket ever created in one response:
fine for 50, slow and memory-hungry for 50,000. Now a list answers one page:

    GET /api/tickets/?page=2&page_size=50
    {"count": 1234, "next": "...?page=3", "previous": "...?page=1", "results": [...]}

page_size defaults to 50 and is capped at 200, so no client can ask for everything at once.
"""
from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200
