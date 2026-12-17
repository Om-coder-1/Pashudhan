from django.core.management.base import BaseCommand
from django.conf import settings
from django.db import transaction
from django.core.files.base import ContentFile
from shop.models import *
from shop.schema import *
import secrets
class Command(BaseCommand):
    @transaction.atomic
    def handle(self,**kw):
        if not settings.DEBUG or User.objects.exists():
            self.stdout.write('Demo skipped. Requires a new empty local database.')
            return
        for key in ['buyer','seller','reviewer','admin']:
            pw=secrets.token_urlsafe(12)
            u=User.objects.create_user(key+'@example.com',key+'@example.com',pw,first_name=key.title()+' Demo')
            Profile.objects.create(owner=u,role=key if key in ['reviewer','admin'] else 'customer',scope=KINDS if key=='reviewer' else [],data={'District':'Pune'})
            self.stdout.write(u.email+'   '+pw)
            if key=='seller': seller=u
        for k,price,d in zip(KINDS,[65000,100,32500],[dict(breed='Gir',animal='Cow',age='4–5 years',milk='Yes',negotiable='Yes',visit='Available'),dict(product='Paneer',size='250',unit='g',delivery='Both',fee='20',storage='Refrigerated'),dict(product='Milking machine',condition='Used',unit='Piece',visit='Available',working='Working',delivery='Pickup',negotiable='Yes')]):
            d.update(District='Pune',State='Maharashtra',Village='Baramati',price=str(price),note='Sample listing for local testing only.')
            x=Listing.objects.create(owner=seller,kind=k,title=title(d)+' • Demo',price=price,state='Active',data=d,stock=20 if k=='Dairy' else 1)
            Photo.objects.create(listing=x,slot='Product',file=ContentFile((settings.BASE_DIR/'static/img'/f'{k.lower()}.webp').read_bytes(),name='demo.webp'),digest='demo')
