from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _

from danbw_website import constants


class User(AbstractUser):
    def __str__(self):
        return self.first_name + " " + self.last_name


class UserProfile(models.Model):
    """Represents a user profile"""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="profile"
    )
    dojo = models.CharField(_("Dojo"), max_length=100)
    grade = models.IntegerField(
        _("Grade"), choices=constants.GRADE_CHOICES, default=constants.RED_BELT)
