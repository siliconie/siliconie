from django.db import models

from siliconie.kernel.data import ContainerModel


class Note(ContainerModel):
    title = models.CharField(max_length=200)


class Seen(models.Model):
    """What the listener saw, kept outside any container so tests can read it."""

    event = models.CharField(max_length=200)
    title = models.CharField(max_length=200)
