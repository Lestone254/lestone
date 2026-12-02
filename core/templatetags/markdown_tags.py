from django import template
from django.utils.safestring import mark_safe
from markdown_it import MarkdownIt

register = template.Library()

# "js-default" leaves raw HTML escaped and refuses javascript: links,
# so whatever is typed in the admin can't inject scripts into the page.
_md = MarkdownIt("js-default")


@register.filter
def markdown(text):
    return mark_safe(_md.render(text or ""))
