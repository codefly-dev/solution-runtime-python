from src.framework.plugin import Plugin
from src.plugins.shortlist import plugin

# Plugin registry — module agents add plugin instances here.
plugins: list[Plugin] = [plugin]
