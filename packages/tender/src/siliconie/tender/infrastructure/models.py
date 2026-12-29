from django.db import models

from siliconie.kernel import new_id


class Tender(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    title = models.CharField(max_length=200)
    reference = models.CharField(max_length=60, blank=True, default="")
    description = models.TextField(blank=True, default="")
    category = models.CharField(max_length=15)
    visibility = models.CharField(max_length=10)
    method = models.CharField(max_length=20, blank=True, default="")
    bill_id = models.UUIDField(null=True, blank=True)
    version_id = models.UUIDField(null=True, blank=True)
    closes_at = models.DateTimeField(null=True, blank=True)
    questions_until = models.DateTimeField(null=True, blank=True)
    needs = models.JSONField(default=list)
    criteria = models.JSONField(default=list)
    price_weight = models.DecimalField(max_digits=5, decimal_places=2)
    pass_mark = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    scorers_needed = models.PositiveSmallIntegerField(default=1)
    validity_days = models.PositiveSmallIntegerField(default=90)
    security = models.CharField(max_length=1000, blank=True, default="")
    security_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    site_visit_at = models.DateTimeField(null=True, blank=True)
    site_visit = models.CharField(max_length=1000, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    show_result = models.BooleanField(default=False)
    documents = models.JSONField(default=list)
    status = models.CharField(max_length=10)
    sheet_id = models.UUIDField(null=True, blank=True)
    reason = models.CharField(max_length=2000, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField()
    published_at = models.DateTimeField(null=True, blank=True)
    opened_at = models.DateTimeField(null=True, blank=True)
    opened_by = models.UUIDField(null=True, blank=True)
    evaluated_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "tender_tender"
        constraints = [models.UniqueConstraint(fields=["container_id", "reference"],
                                               condition=~models.Q(reference=""), name="tender_tender_reference")]
        indexes = [models.Index(fields=["container_id", "status", "id"], name="tender_tender_place"),
                   models.Index(fields=["status", "visibility", "closes_at"], name="tender_tender_open")]


class Addendum(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name="+")
    number = models.PositiveIntegerField()
    text = models.TextField()
    documents = models.JSONField(default=list)
    closes_at = models.DateTimeField(null=True, blank=True)
    new_bill = models.BooleanField(default=False)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField()

    class Meta:
        db_table = "tender_addendum"
        constraints = [models.UniqueConstraint(fields=["tender", "number"], name="tender_addendum_number")]


class Question(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name="+")
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    place_id = models.UUIDField(null=True, blank=True)
    text = models.TextField()
    answer = models.TextField(blank=True, default="")
    answered_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField()
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "tender_question"


class Invitation(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name="invitations")
    place_id = models.UUIDField(null=True, blank=True, db_index=True)
    person_id = models.UUIDField(null=True, blank=True, db_index=True)

    class Meta:
        db_table = "tender_invitation"
        constraints = [models.UniqueConstraint(fields=["tender", "place_id"], name="tender_invitation_place"),
                       models.UniqueConstraint(fields=["tender", "person_id"], name="tender_invitation_person")]


class Bid(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    tender = models.ForeignKey(Tender, on_delete=models.PROTECT, related_name="+")
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    place_id = models.UUIDField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=15)
    offer_id = models.UUIDField(null=True, blank=True)
    improved_id = models.UUIDField(null=True, blank=True)
    improve = models.CharField(max_length=2000, blank=True, default="")
    note = models.CharField(max_length=4000, blank=True, default="")
    security = models.CharField(max_length=1000, blank=True, default="")
    security_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    documents = models.JSONField(default=list)
    changed = models.BooleanField(default=False)
    reason = models.CharField(max_length=1000, blank=True, default="")
    entry_id = models.UUIDField(null=True, blank=True)
    passed = models.BooleanField(null=True, blank=True)
    rank = models.PositiveIntegerField(null=True, blank=True)
    score = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField()
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "tender_bid"
        constraints = [
            models.UniqueConstraint(fields=["tender", "place_id"], name="tender_bid_place_once",
                                    condition=models.Q(place_id__isnull=False) & ~models.Q(status="withdrawn")),
            models.UniqueConstraint(fields=["tender", "person_id"], name="tender_bid_person_once",
                                    condition=models.Q(place_id__isnull=True) & ~models.Q(status="withdrawn"))]


class Award(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    tender = models.ForeignKey(Tender, on_delete=models.PROTECT, related_name="+")
    container_id = models.UUIDField()
    bid = models.ForeignKey(Bid, on_delete=models.PROTECT, related_name="+")
    offer_id = models.UUIDField()
    amount = models.DecimalField(max_digits=20, decimal_places=2)
    currency = models.CharField(max_length=3)
    note = models.CharField(max_length=2000, blank=True, default="")
    status = models.CharField(max_length=10)
    proposed_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "tender_award"
        constraints = [models.UniqueConstraint(fields=["tender"], name="tender_award_one_live",
                                               condition=models.Q(status__in=["proposed", "given", "accepted"]))]
