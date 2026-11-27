from django.db import models
from django.utils.translation import gettext_lazy as _


class NameTitleChoices(models.TextChoices):
    MR = "MR", _("Mr.")
    MRS = "MRS", _("Mrs.")
    MS = "MS", _("Ms.")
    MISS = "MISS", _("Miss")
    DR = "DR", _("Dr.")
    PROF = "PROF", _("Prof.")


class UserRoleChoices(models.TextChoices):
    DIRECTOR = "DIRECTOR", _("Director")  # full control
    ADMIN = "ADMIN", _("Admin")  # partial control (day-to-day shop work)
    CUSTOMER = "CUSTOMER", _("Customer")  # orders + own dashboard