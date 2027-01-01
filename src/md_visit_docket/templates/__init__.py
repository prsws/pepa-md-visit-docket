"""Lab templates: one file per lab, each reading that lab's layout with fixed
rules and no model.

A template is a module with read(path). It returns a Report, raises NotThisLab
when the document is not from its lab, or raises NotReadable when it is but
cannot be read. Add a new template to TEMPLATES and the docket uses it.
"""
from md_visit_docket.templates import lab_plaza_caparra
from md_visit_docket.templates.common import NotReadable, NotThisLab, Report

TEMPLATES = (lab_plaza_caparra,)

__all__ = ["NotReadable", "NotThisLab", "Report", "TEMPLATES", "read_with_template"]


def read_with_template(path) -> Report | None:
    """The report as read by the first template that can, or None when no
    template recognizes it. A report from a lab we know that cannot be read
    raises NotReadable, so that it is not handed on to be guessed at."""
    refused = None
    for template in TEMPLATES:
        try:
            return template.read(path)
        except NotThisLab:
            continue
        except NotReadable as e:
            refused = refused or e
    if refused:
        raise refused
    return None
