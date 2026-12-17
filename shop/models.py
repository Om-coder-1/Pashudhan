from django.db import models as m
from django.contrib.auth.models import User

class Record(m.Model):
    owner=m.ForeignKey(User,on_delete=m.PROTECT)
    created=m.DateTimeField(auto_now_add=True)
    updated=m.DateTimeField(auto_now=True)
    data=m.JSONField(default=dict)
    class Meta:
        abstract=True

class Profile(Record):
    owner=m.OneToOneField(User,on_delete=m.CASCADE,related_name='profile')
    role=m.CharField(max_length=20,default='customer')
    scope=m.JSONField(default=list)
    seller=m.CharField(max_length=25,default='Unverified')
    saved=m.JSONField(default=list)
    cart=m.JSONField(default=dict)

class Application(Record):
    state=m.CharField(max_length=30,default='Pending')
    note=m.TextField(blank=True)
    reviewer=m.ForeignKey(User,null=True,related_name='+',on_delete=m.PROTECT)
    evidence=m.FileField(upload_to='documents',blank=True)

class Listing(Record):
    kind=m.CharField(max_length=20)
    title=m.CharField(max_length=200,blank=True)
    price=m.DecimalField(max_digits=12,decimal_places=2,default=0)
    stock=m.PositiveIntegerField(default=0)
    state=m.CharField(max_length=30,default='Draft')
    agent=m.ForeignKey(User,null=True,related_name='+',on_delete=m.PROTECT)
    author=m.ForeignKey(User,null=True,related_name='+',on_delete=m.PROTECT)
    note=m.TextField(blank=True)
    fixes=m.JSONField(default=list)
    def images(self):
        return {x.slot:f'/photo/{x.pk}/' for x in self.photo_set.all()}

class Photo(m.Model):
    listing=m.ForeignKey(Listing,on_delete=m.CASCADE)
    slot=m.CharField(max_length=30)
    file=m.FileField(upload_to='photos')
    digest=m.CharField(max_length=64)
    class Meta:
        unique_together=[('listing','slot'),('listing','digest')]

class Deal(Record):
    item=m.ForeignKey(Listing,on_delete=m.PROTECT)
    state=m.CharField(max_length=30)
    quantity=m.PositiveIntegerField(default=1)
    amount=m.DecimalField(max_digits=18,decimal_places=2)
    reserved=m.BooleanField(default=False)
    turn=m.CharField(max_length=10,default='seller')

class Event(Record):
    kind=m.CharField(max_length=20)
    recipient=m.ForeignKey(User,null=True,related_name='+',on_delete=m.PROTECT)
    item=m.ForeignKey(Listing,null=True,on_delete=m.PROTECT)
    text=m.TextField()
    state=m.CharField(max_length=20,default='Open')
