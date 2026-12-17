import json,re,tempfile,io
from django.test import TestCase,override_settings,Client
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from .models import *
from .schema import validate,localdate
from PIL import Image

@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class Journeys(TestCase):
    def setUp(self):
        cache.clear()
        for role in ['admin','buyer','seller','reviewer','applicant']:
            u=User.objects.create_user(role+'@example.com',role+'@example.com',first_name=role)
            Profile.objects.create(owner=u,role='customer' if role in ['buyer','seller'] else role,scope=['Cows','Dairy','Equipment'] if role=='reviewer' else [])
            setattr(self,role,u)
        self.base=dict(price='100',stock='20',State='Maharashtra',Village='A',District='Pune',delivery='Pickup')
        self.cow=dict(self.base,animal='Cow',breed='Gir',age='Unknown',milk='Dry',calved='Unknown',births='Unknown',pregnant='No',calf='No',health='Unknown',vaccinated='Unknown',negotiable='Yes',visit='Available',delivery='Discuss')
        self.dairy=dict(self.base,product='Paneer',size='250',unit='g',pack='Loose',ingredients='Milk',storage='Refrigerated',made=str(localdate()),expiry=str(localdate()),mark='Use by',source='Cow milk')
    def call(self,u,op,fail=False,file=None,**kw):
        if u:self.client.force_login(u)
        q={'body':json.dumps(dict(op=op,**kw))}
        if file:q['file']=file
        r=self.client.post('/api/',q)
        self.assertEqual(r.status_code,400 if fail else 200,r.content[:300])
        return r.json()
    def jpg(self,i):
        out=io.BytesIO()
        Image.new('RGB',(120,120),(i*30,20,80)).save(out,'JPEG')
        return SimpleUploadedFile('cow.jpg',out.getvalue())
    def publish(self,k,data,slots):
        self.call(self.seller,'draft',kind=k,data=data)
        x=Listing.objects.latest('pk')
        self.call(self.seller,'submit',id=x.pk,agree=True,data=data,fail=True)
        for i,slot in enumerate(slots):self.call(self.seller,'upload',slot=slot,id=x.pk,file=self.jpg(i))
        if len(slots)>1:self.call(self.seller,'upload',id=x.pk,slot=slots[1],file=self.jpg(0),fail=True)
        self.call(self.seller,'submit',id=x.pk,agree=True,data=data)
        self.call(self.buyer,'review',cmd='Claim',id=x.pk,fail=True)
        self.call(self.reviewer,'review',cmd='Claim',id=x.pk)
        self.call(self.reviewer,'review',cmd='Active',id=x.pk)
        x.refresh_from_db()
        self.assertEqual(x.state,'Active')
        return x
    def test_sale(self):
        x=self.publish('Dairy',self.dairy,['Product'])
        self.call(self.buyer,'cart',id=x.pk,qty=3)
        self.call(self.buyer,'checkout',data={'mode1':'Pickup','price1':'100.00'})
        x.refresh_from_db()
        self.assertEqual(x.stock,17)
        self.assertEqual(Deal.objects.get().amount,300)
        for u,cmd in [(self.seller,'Accept'),(self.seller,'Ready'),(self.buyer,'Complete')]:self.call(u,'deal',cmd=cmd,id=1)
        self.assertEqual(Deal.objects.get().state,'Completed')
    def test_cancel(self):
        x=self.publish('Dairy',self.dairy,['Product'])
        self.call(self.buyer,'cart',id=x.pk,qty=3)
        self.call(self.buyer,'checkout',data={'mode1':'Pickup','price1':'100.00'})
        self.call(self.buyer,'deal',id=1,cmd='Cancel')
        self.call(self.buyer,'deal',id=1,cmd='Cancel',fail=True)
        x.refresh_from_db();self.assertEqual(x.stock,20)
    def test_cow(self):
        x=self.publish('Cows',self.cow,['Front','Left','Right','Rear'])
        self.call(self.buyer,'request',id=x.pk,cmd='Visit',data={'when':'Tomorrow'})
        self.call(self.seller,'deal',id=1,cmd='Schedule',when='Tomorrow')
        self.call(self.buyer,'deal',id=1,cmd='Offer')
        self.call(self.seller,'deal',id=1,cmd='Counter',amount='90')
        self.call(self.buyer,'deal',id=1,cmd='Accept')
        self.call(self.seller,'deal',id=1,cmd='Ready')
        self.call(self.buyer,'deal',id=1,cmd='Complete')
        x.refresh_from_db();self.assertEqual(x.state,'Sold')
    def test_review(self):
        self.call(self.applicant,'apply',data=dict(State='M',District='P',languages='EN',qualification='BA',background='Other',experience='2',categories='Dairy',agree=True))
        self.call(self.applicant,'decision',id=1,cmd='Approved',scope=['Dairy'],fail=True)
        self.call(self.admin,'decision',id=1,cmd='Approved',scope=['Cows'],fail=True)
        self.call(self.admin,'decision',id=1,cmd='Approved',scope=['Dairy'])
        self.call(self.admin,'decision',id=1,cmd='Approved',scope=['Dairy'],fail=True)
        self.assertEqual(Profile.objects.get(owner=self.applicant).role,'reviewer')
    def test_equipment(self):
        self.publish('Equipment',dict(self.base,product='Sprayer',brand='Local',condition='New',unit='Piece',working='Working',damage='No',missing='No',visit='Available',negotiable='No',**{'Tank litres':'5','Power source':'Battery'}),['Product','Side','Components'])
    def test_pack(self):
        d=dict(self.dairy,product='Milk',size='500',unit='mL',pack='Packaged',treatment='Pasteurised',brand='Local',supply='One-time',session='Morning')
        self.assertEqual(validate('Dairy',d)[0]['size'],'500')
    def test_otp(self):
        self.call(None,'send',purpose='register',email='om@example.org')
        code=re.search(r'\d{6}',mail.outbox[0].body)[0]
        a=dict(purpose='register',email='om@example.org',name='Om',phone='1234567890',terms=True,password='Lovely-moon41',confirm='Lovely-moon41',code=code)
        self.assertEqual(self.call(None,'verify',**a)['role'],'customer')
        self.call(None,'verify',**a,fail=True)
    def test_anonymous(self):
        self.call(None,'draft',kind='Cows',fail=True)
    def test_specific_correction(self):
        x=self.publish('Cows',self.cow,['Front','Left','Right','Rear'])
        x.state='Pending';x.save()
        self.call(self.reviewer,'review',id=x.pk,cmd='Changes',note='Replace rear photo',fixes=['Photo Rear'])
        self.call(self.seller,'upload',id=x.pk,slot='Left',file=self.jpg(5),fail=True)
        self.call(self.seller,'upload',id=x.pk,slot='Rear',file=self.jpg(5))
        self.call(self.seller,'submit',id=x.pk,data=dict(self.cow,price='200'),agree=True,fail=True)
        self.call(self.seller,'submit',id=x.pk,data=self.cow,agree=True)
    def test_private_photo(self):
        self.call(self.seller,'draft',kind='Cows',data=self.cow)
        self.call(self.seller,'upload',id=1,slot='Left',file=self.jpg(2))
        self.assertEqual(Client().get('/photo/1/').status_code,404)
    def test_staff_code_is_required(self):
        self.admin.set_password('Strong-Password-123')
        self.admin.save()
        self.assertTrue(self.call(None,'password',email=self.admin.email,password='Strong-Password-123')['sent'])
        self.assertEqual(self.call(None,'get')['role'],'guest')
        code=re.search(r'\d{6}',mail.outbox[0].body)[0]
        self.assertEqual(self.call(None,'verify',email=self.admin.email,purpose='staff',code=code)['role'],'admin')
    def test_no_self_review(self):
        self.call(self.reviewer,'draft',kind='Cows',seller=self.seller.email,consent=True,data=self.cow)
        x=Listing.objects.get();x.state='Pending';x.save()
        self.call(self.reviewer,'review',id=x.pk,cmd='Claim',fail=True)
    def test_short_stock(self):
        x=self.publish('Dairy',self.dairy,['Product'])
        self.call(self.buyer,'cart',id=x.pk,qty=3)
        x.stock=1;x.save()
        self.call(self.buyer,'checkout',data={'mode1':'Pickup','price1':'100.00'},fail=True)
        self.assertFalse(Deal.objects.exists())
    def test_timeout_once(self):
        from django.utils.timezone import now
        from datetime import timedelta
        from .reservations import expire_orders
        x=self.publish('Dairy',self.dairy,['Product'])
        self.call(self.buyer,'cart',id=x.pk,qty=3)
        self.call(self.buyer,'checkout',data={'mode1':'Pickup','price1':'100.00'})
        Deal.objects.update(created=now()-timedelta(hours=25))
        self.assertEqual(expire_orders(),1)
        self.assertEqual(expire_orders(),0)
        x.refresh_from_db()
        self.assertEqual(x.stock,20)
    def test_location_rounds(self):
        data,_=validate('Dairy',dict(self.dairy,areaPoint='18.52124,73.85675'))
        self.assertEqual(data['areaPoint'],'18.50,73.85')
    def test_location_invalid(self):
        from django.core.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            validate('Dairy',dict(self.dairy,areaPoint='91,360'))
    def test_oversized_scope(self):
        self.call(self.applicant,'apply',data=dict(State='M',District='P',languages='EN',qualification='BA',background='Other',experience='2',categories='Dairy,Invalid',agree=True),fail=True)
