import json,secrets,hashlib,io,logging
from decimal import Decimal
from django.shortcuts import render,get_object_or_404
from django.http import JsonResponse,FileResponse,Http404
from django.contrib.auth import login,logout,authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.core.mail import send_mail
from django.core.cache import cache
from django.utils.crypto import salted_hmac,constant_time_compare
from django.db import transaction,IntegrityError
from django.core.exceptions import ObjectDoesNotExist
from django.views.decorators.http import require_POST
from django.utils.timezone import localdate,localtime
from django.views.decorators.cache import never_cache
from PIL import Image,ImageOps
from .models import *
from .schema import *
from .reservations import expire_orders,release
from django.conf import settings

def index(request): return render(request,'index.html')
def need(ok,msg='Action unavailable'):
    if not ok: raise ValidationError(msg)
def active(x):
    day=str(localdate())
    return x.state=='Active' and x.owner.is_active and x.stock>0 and x.data.get('expiry',day)>=day and x.data.get('date',day)==day and localdate().strftime('%a') in x.data.get('days','Mon,Tue,Wed,Thu,Fri,Sat,Sun')
def role(u): return u.profile.role if u.is_authenticated and hasattr(u,'profile') else 'guest'
def permitted(u,x):
    return active(x) or u.is_authenticated and (x.owner_id==u.id or role(u)=='admin' or role(u)=='reviewer' and x.kind in u.profile.scope and (x.agent_id==u.id or x.author_id==u.id or x.state=='Pending') or x.state in ['Sold','Reserved','Active','Paused'] and Deal.objects.filter(owner=u,item=x).exists())

@never_cache
def photo(request,pk):
    ph=get_object_or_404(Photo,pk=pk)
    if not permitted(request.user,ph.listing): raise Http404
    return FileResponse(ph.file.open(),content_type='image/webp' if ph.file.name.endswith('webp') else 'image/jpeg')
@never_cache
def proof(request,pk):
    a=get_object_or_404(Application,pk=pk)
    if role(request.user)!='admin' or not a.evidence: raise Http404
    return FileResponse(a.evidence.open(),as_attachment=True,content_type='application/octet-stream')

def mail(to,body):
    try: send_mail('Pashudhan • Account update',body,None,[to])
    except Exception:
        logging.warning('Email delivery failed')
        return False
    return True
def pack(x,u):
    private=x.owner_id==u.id or role(u)=='admin' or role(u)=='reviewer' and x.kind in u.profile.scope and u.id in [x.author_id,x.agent_id]
    previous={}
    if private and x.state in ['Pending','Escalated']:
        old=list(x.event_set.filter(kind='Revision').order_by('-pk')[:2])
        if len(old)==2: previous={k:v for k,v in old[1].data.items() if x.data.get(k)!=v}
    ratings=[int(o.data['rating']) for o in x.deal_set.all() if o.state=='Completed' and o.data.get('rating')]
    return dict(rating=round(sum(ratings)/len(ratings),1) if ratings else None,previous=previous,id=x.id,state=x.state,kind=x.kind,owner=x.owner_id,name=x.owner.first_name,agent=x.agent_id,author=x.author_id,
        title=x.title or 'Untitled '+x.kind,price=x.price,stock=x.stock,photos=x.images(),data=x.data,active=active(x),
        note=x.note if private else '',fixes=x.fixes if private else [],created=localtime(x.created).strftime('%d %b %H:%M'),stamp=x.created.timestamp(),verified=x.owner.profile.seller=='Verified')
def dashboard(u):
    r=role(u)
    p=u.profile if r!='guest' else None
    data=dict(role=r,today=str(localdate()),items=[],deals=[],events=[],people=[],applications=[],me={},schemas={k:schema(k,{}) for k in KINDS})
    for x in Listing.objects.select_related('owner__profile').prefetch_related('photo_set','deal_set').order_by('-created'):
        if permitted(u,x): data['items'].append(pack(x,u))
    if not p: return data
    data['me']=dict(id=u.id,name=u.first_name,email=u.email,saved=p.saved,cart=p.cart,seller=p.seller,scope=p.scope,**p.data)
    if r=='admin':
        data['people']=[dict(id=z.owner_id,name=z.owner.first_name,email=z.owner.email,seller=z.seller,role=z.role,enabled=z.owner.is_active,scope=z.scope) for z in Profile.objects.select_related('owner')]
    for a in Application.objects.select_related('owner').order_by('-updated'):
        if a.owner_id==u.id or r=='admin': data['applications'].append(dict(id=a.id,user=a.owner_id,name=a.owner.first_name,email=a.owner.email,phone=a.owner.profile.data.get('phone',''),state=a.state,note=a.note,data=a.data,proof=bool(a.evidence),date=str(a.created.date())))
    for o in Deal.objects.select_related('item__owner','owner').order_by('-updated'):
        if r=='admin' or u.id in [o.owner_id,o.item.owner_id]:
            data['deals'].append(dict(id=o.id,buyer=o.owner_id,seller=o.item.owner_id,customer=o.owner.first_name,vendor=o.item.owner.first_name,item=o.item_id,state=o.state,amount=o.amount,turn=o.turn,quantity=o.quantity,data=o.data,date=str(localtime(o.updated).date()),placed=localtime(o.created).strftime('%d %b %Y, %H:%M')))
    for e in Event.objects.select_related('owner').order_by('-created'):
        if e.kind!='Revision' and (r=='admin' or u.id in [e.recipient_id,e.owner_id] and e.kind!='Audit'):
            data['events'].append(dict(id=e.id,kind=e.kind,user=e.owner_id,name=e.owner.first_name,to=e.recipient_id,item=e.item_id,text=e.text,state=e.state,date=localtime(e.created).strftime('%d %b %H:%M')))
    return data

def image(file):
    need(file and file.size<=12*1024*1024,'Choose an image under 12 MB')
    try:
        im=Image.open(file)
        need(im.width*im.height<=32000000 and min(im.size)>=100)
        im=ImageOps.exif_transpose(im).convert('RGB')
        im.thumbnail((1600,1600))
        out=io.BytesIO()
        im.save(out,'JPEG',quality=88)
        return out.getvalue()
    except Exception: raise ValidationError('Choose a clear JPG, PNG or WebP photo')

def limited(key,n):
    cache.add(key,0,300)
    need(cache.incr(key)<=n,'Too many attempts. Try again in five minutes.')

def account(req,b,op):
    email=b.get('email','').strip().lower()
    validate_email(email)
    need(len(email)<=150)
    purpose=b.get('purpose','login')
    need(purpose in ('login','register','apply','reset','staff'))
    password=b.get('password','')
    key='otp:'+hashlib.sha256((email+purpose).encode()).hexdigest()
    limited('auth:'+req.META.get('REMOTE_ADDR',''),80)
    u=User.objects.filter(username=email).first()
    if op=='password' or purpose=='staff' and op=='send':
        limited('pw:'+email,15)
        u=authenticate(req,username=email,password=password)
        need(u,'Check your email and password')
        if role(u) in ('admin','reviewer'):
            purpose='staff'
            key='otp:'+hashlib.sha256((email+purpose).encode()).hexdigest()
            req.session['first_factor']=[email,u.get_session_auth_hash()]
        else:
            login(req,u)
            req.session.set_expiry(1209600 if b.get('remember') else 0)
            return dashboard(u)
    if op in ['send','password']:
        need(cache.add('wait:'+key,1,45),'Please wait 45 seconds before resending')
        limited('send:'+email,8)
        code=str(secrets.randbelow(1000000)).zfill(6)
        if purpose in ['register','apply']: need(not u,'Sign in with your existing account')
        if purpose in ['register','apply'] or u and u.is_active and (purpose!='login' or role(u) not in ['admin','reviewer']):
            cache.set(key,salted_hmac(key,code).hexdigest(),300)
            need(mail(email,'Your code is '+code+'. It expires in five minutes. Do not share this code.'),'Mail not sent. Check SMTP settings.')
        return dict(sent=True,purpose=purpose,local=settings.DEBUG and not settings.EMAIL_HOST)
    limited('verify:'+email,10)
    need(constant_time_compare(cache.get(key,''),salted_hmac(key,b.get('code','')).hexdigest()),'Incorrect or expired code')
    if purpose in ['register','apply','reset']:
        need(b.get('confirm')==password,'Passwords differ')
        validate_password(password,u)
        if purpose=='reset':
            need(u and u.is_active)
            u.set_password(password)
            u.save()
            cache.delete(key)
            return dict(reset=True)
        need(not u and b.get('terms') and b.get('name','').strip() and b.get('phone','').isdigit() and 10<=len(b['phone'])<=15,'Check name, terms and phone number')
        u=User.objects.create_user(email,email,password,first_name=b['name'][:100])
        Profile.objects.create(owner=u,role='applicant' if purpose=='apply' else 'customer',data={'phone':b['phone']})
    need(u and u.is_active)
    if role(u) in ['admin','reviewer']:
        need(purpose=='staff' and req.session.pop('first_factor',None)==[email,u.get_session_auth_hash()],'Sign in with your staff password')
    cache.delete(key)
    login(req,u)
    req.session.set_expiry(0)
    return dashboard(u)

def execute(req,b):
    op=b.get('op')
    u=req.user
    if op=='get': return dashboard(u)
    if op=='logout':
        logout(req)
        return dashboard(req.user)
    if op in ['send','verify','password']:
        need(not u.is_authenticated,'Sign out first')
        return account(req,b,op)
    r=role(u)
    need(r!='guest','Please sign in')
    p=u.profile
    admin=r=='admin'
    customer=r=='customer'
    pk=b.get('id')
    cmd=b.get('cmd','')
    note=b.get('note','').strip()[:600]
    d=b.get('data',{})
    need(isinstance(d,dict))
    def event(kind,text,to=None,item=None):
        Event.objects.create(owner=u,recipient=to,kind=kind,text=text,item=item)
    if op=='profile':
        for field in ['phone','address','Village','District','State','language']:
            if field in d: p.data[field]=str(d[field])[:250]
        if d.get('name'): u.first_name=d['name'][:100];u.save()
        if cmd=='verify' and customer: p.seller='Pending'
        p.save()
    elif op=='apply':
        need(r in ['customer','applicant'])
        need(all(d.get(i) for i in ['State','District','languages','qualification','background','experience','categories','agree']))
        need(set(d['categories'].split(','))<=set(KINDS))
        a=Application.objects.filter(owner=u).last()
        need(not a or a.state in ['Changes','Rejected','Withdrawn'])
        if not a or a.state!='Changes': a=Application(owner=u)
        if req.FILES:
            from django.core.files.base import ContentFile
            a.evidence.save('evidence.jpg',ContentFile(image(req.FILES['file'])),save=False)
        a.data=d;a.state='Pending';a.note='';a.save()
        for ap in Profile.objects.filter(role='admin'):
            event('Notice',f'Application #{a.id} awaiting review',ap.owner)
        event('Notice',f'Application #{a.id} submitted',u)
        transaction.on_commit(lambda:mail(u.email,'Application received. You can track your status in Pashudhan.'))
    elif op=='decision':
        a=Application.objects.get(pk=pk)
        need(a.state in ['Pending','Changes'])
        if cmd=='Withdrawn': need(a.owner==u)
        else:
            need(admin and a.state=='Pending' and cmd in ['Approved','Changes','Rejected'])
            a.reviewer=u
            if cmd=='Approved':
                target=a.owner.profile
                scope=b['scope']
                need(scope and set(scope)<=set(a.data['categories'].split(',')))
                need(target.role in ['customer','applicant'] and a.owner.is_active)
                need(not Listing.objects.filter(owner=a.owner).exclude(state__in=['Archived','Sold','Rejected']).exists() and not Deal.objects.filter(owner=a.owner).exclude(state__in=['Completed','Cancelled']).exists(),'Close marketplace activity before appointment')
                target.role='reviewer';target.scope=scope;target.cart={};target.save()
                revoke(a.owner)
            else: need(note,'Add a reason')
        a.state=cmd;a.note=note;a.save()
        event('Notice',f'Application #{pk} • {cmd} '+note,a.owner)
        transaction.on_commit(lambda:mail(a.owner.email,'Reviewer application: '+cmd+' '+note))
    elif op=='person':
        need(admin)
        t=Profile.objects.get(owner_id=pk)
        need(t.role!='admin')
        if cmd in ['Verified','Declined']: t.seller=cmd
        elif cmd=='Scope':
            need(t.role=='reviewer' and b['scope'] and set(b['scope'])<=set(KINDS))
            t.scope=b['scope']
        elif cmd=='Revoke':
            need(t.role=='reviewer')
            t.role='customer';t.scope=[]
            Application.objects.filter(owner=t.owner,state='Approved').update(state='Revoked')
        else:
            need(cmd in ['Suspend','Restore'])
            t.owner.is_active=cmd=='Restore';t.owner.save()
        t.save()
        if cmd in ['Revoke','Suspend','Scope']:
            Listing.objects.filter(agent=t.owner,state='Pending').update(agent=None)
            revoke(t.owner)
        event('Notice','Account update • '+cmd,t.owner)
    elif op=='schema':
        need(b['kind'] in KINDS)
        return dict(schema=schema(b['kind'],d))
    elif op in ['draft','upload','remove','submit','delete']:
        if pk:
            x=Listing.objects.get(pk=pk)
            need(x.state in ['Draft','Changes','Rejected','Paused'] and (customer and x.owner==u or r=='reviewer' and x.author==u and x.kind in p.scope))
            need(not x.deal_set.exclude(state__in=['Completed','Cancelled']).exists(),'Finish open transactions before editing')
        else:
            need(op=='draft' and b['kind'] in KINDS)
            owner=u
            if r=='reviewer':
                need(b['kind'] in p.scope and b.get('consent'))
                owner=User.objects.get(username=b['seller'].strip().lower(),profile__role='customer',is_active=True)
            else: need(customer)
            x=Listing.objects.create(owner=owner,author=u,kind=b['kind'])
        if op=='delete':
            need(not x.deal_set.exists() and x.state=='Draft')
            x.delete()
            return dashboard(u)
        if op in ['upload','remove']:
            from django.core.files.base import ContentFile
            slot=b['slot']
            if x.state=='Changes' and x.fixes: need('Photo '+slot in x.fixes,'This photograph was not marked for correction')
            need(slot in schema(x.kind,x.data)[1]+['Extra','Detail'])
            x.photo_set.filter(slot=slot).delete()
            if op=='upload':
                raw=image(req.FILES['file'])
                digest=hashlib.sha256(raw).hexdigest()
                need(not x.photo_set.filter(digest=digest).exists(),'Choose a different photograph for each angle')
                Photo.objects.create(listing=x,slot=slot,file=ContentFile(raw,name='photo.jpg'),digest=digest)
        else:
            fields,slots=schema(x.kind,d)
            clean={f['key']:str(d.get(f['key'],''))[:400] for f in fields}
            if x.state=='Changes' and x.fixes:
                for k in x.data:
                    if k in clean and k not in x.fixes: need(clean[k]==x.data[k],'Only change requested fields')
            x.data=clean
            x.title=title(clean)[:200]
            if op=='submit':
                need(b.get('agree'),'Confirm ownership')
                x.data,slots=validate(x.kind,clean)
                need(set(slots)<=set(x.images()),'Complete the required photos')
                x.photo_set.exclude(slot__in=slots+['Extra','Detail']).delete()
                x.price=Decimal(clean['price']);x.stock=int(clean.get('stock',1))
                x.state='Pending';x.agent=None;x.note='';x.fixes=[]
                Event.objects.create(owner=u,item=x,kind='Revision',text='Revision submitted',data=x.data)
                event('Notice',x.title+' • Submitted',x.owner,x)
            else:
                if x.state in ['Rejected','Paused']: x.state='Draft'
                x.save()
                return dict(item=pack(x,u),schema=schema(x.kind,x.data))
        x.save()
        if op in ['upload','remove']: return dict(item=pack(x,u))
    elif op=='review':
        x=Listing.objects.get(pk=pk)
        need(x.state in ['Pending','Escalated'])
        if admin and cmd=='Assign':
            person=Profile.objects.get(owner_id=b['agent'],owner__is_active=True,role='reviewer')
            need(x.kind in person.scope and person.owner not in [x.owner,x.author])
            x.agent=person.owner;x.state='Pending'
        else:
            need((admin or r=='reviewer' and x.kind in p.scope and x.state=='Pending') and u not in [x.owner,x.author])
            if cmd=='Claim':
                need(not x.agent_id,'Already assigned')
                x.agent=u
            else:
                need((admin or x.agent==u) and cmd in ['Active','Rejected','Changes','Escalated'])
                if cmd=='Active':
                    clean,slots=validate(x.kind,x.data)
                    need(set(slots)<=set(x.images()))
                else: need(note,'Add a reason')
                x.note=note
                x.fixes=b.get('fixes',[]) if cmd=='Changes' else []
                need(isinstance(x.fixes,list) and set(x.fixes)<=set(x.data)|{'Photo '+s for s in x.images()})
                x.state=cmd
                event('Decision',x.title+' • '+cmd+' '+note,x.owner,x)
        x.save()
    elif op=='manage':
        x=Listing.objects.get(pk=pk)
        need((customer and x.owner==u or admin) and x.state in ['Active','Paused','Rejected','Changes','Draft','Sold'])
        if cmd=='Refresh':
            need(not x.deal_set.filter(reserved=True).exclude(state__in=['Completed','Cancelled']).exists(),'Finish open orders before replacing the batch')
            need(x.kind!='Cows' and x.state in ['Active','Paused'] and 0<int(b['stock'])<=999999)
            x.stock=int(b['stock'])
            if x.data.get('date'):
                x.data.update(date=str(localdate()),time=localtime().strftime('%H:%M'))
            x.data['stock']=str(x.stock)
        else:
            need(cmd in ['Paused','Active','Archived','Sold'])
            if cmd=='Active': need(x.state=='Paused' and x.price>0)
            if cmd=='Paused': need(x.state=='Active')
            if cmd=='Sold': need(x.state in ['Active','Paused'])
            if cmd in ['Sold','Archived']: need(not x.deal_set.exclude(state__in=['Completed','Cancelled']).exists())
            x.state=cmd
        x.save()
    elif op in ['message','case','resolve','read']:
        if op=='message':
            x=Listing.objects.get(pk=pk)
            to=User.objects.get(pk=b['to'])
            need(note and customer and to!=u and (to==x.owner and permitted(u,x) or u==x.owner and Event.objects.filter(item=x,owner=to,recipient=u,kind='Message').exists()))
            event('Message',note,to,x)
        elif op=='case':
            need(note);event('Case',note)
        elif op=='read': Event.objects.filter(recipient=u).update(state='Read')
        else:
            need(admin and note)
            e=Event.objects.get(pk=pk,kind='Case');e.state='Resolved';e.save()
            event('Notice',f'Case #{pk} • '+note,e.owner)
    else:
        need(customer)
        trade(u,p,b,event)
    if op not in ['read','profile','cart','save','message']: event('Audit',f'{op} {pk or ""} {cmd}')
    return dashboard(u)

def revoke(user):
    from django.contrib.sessions.models import Session
    for s in Session.objects.all():
        if s.get_decoded().get('_auth_user_id')==str(user.id): s.delete()

def trade(u,p,b,event):
    op=b['op'];pk=b.get('id');cmd=b.get('cmd')
    d=b.get('data',{})
    if op in ['cart','save','request']:
        x=Listing.objects.get(pk=pk)
        if op=='save':
            need(active(x) or x.pk in p.saved)
            if x.pk in p.saved: p.saved.remove(x.pk)
            else: p.saved.append(x.pk)
            p.save();return
        need(u!=x.owner)
        if op=='cart':
            n=int(b['qty'])
            need(x.kind!='Cows')
            if n:
                need(active(x) and int(x.data.get('minimum',1))<=n<=x.stock,'Check stock and minimum')
                p.cart[str(x.pk)]=n
            else: p.cart.pop(str(x.pk),None)
            p.save();return
        need(active(x) and cmd in ['Visit','Offer','Regular'])
        need(not Deal.objects.filter(owner=u,item=x).exclude(state__in=['Completed','Cancelled']).exists(),'You have an open request')
        if cmd=='Visit': need(x.data.get('visit') in ['Available','By appointment'] and d.get('when'))
        if cmd=='Regular': need(x.data.get('supply') in ['Daily','Selected days'] and d.get('when'))
        if cmd=='Offer': need(x.data.get('negotiable')=='Yes' or x.kind=='Cows')
        amount=Decimal(d.get('amount') or x.price)
        need(0<amount<100000000 and amount.as_tuple().exponent>=-2)
        if x.data.get('negotiable')!='Yes': need(amount==x.price)
        n=int(d.get('qty') or 1)
        need(int(x.data.get('minimum',1))<=n<=x.stock)
        Deal.objects.create(owner=u,item=x,state=cmd,quantity=n,amount=amount*n,data={'title':x.title,'when':str(d.get('when',''))[:150],'method':'Arrange directly','unit':str(x.price),'batch':x.data.get('date','')})
        event('Notice',cmd+' • '+x.title,x.owner,x);return
    if op=='checkout':
        need(p.cart,'Your cart is empty')
        for key,n in p.cart.items():
            x=Listing.objects.get(pk=key)
            need(active(x) and x.kind!='Cows' and int(x.data.get('minimum',1))<=n<=x.stock and x.owner!=u,'Stock changed. Check your cart.')
            method=d['mode'+key]
            need(method in ['Pickup','Delivery'] and x.data['delivery'] in [method,'Both'])
            need(str(x.price)==d['price'+key],'Price changed. Refresh your cart.')
            address=d.get('address','') if method=='Delivery' else ''
            need(method!='Delivery' or address.strip(),'Delivery address required')
            fee=Decimal(x.data.get('fee',0)) if method=='Delivery' else 0
            x.stock-=n;x.save()
            Deal.objects.create(owner=u,item=x,state='Ordered',reserved=True,quantity=n,amount=x.price*n+fee,data={'title':x.title,'method':method,'address':address[:250],'unit':str(x.price),'fee':str(fee),'batch':x.data.get('batch',x.data.get('date',''))})
            event('Notice',f'New order • {x.title}',x.owner,x)
        p.cart={};p.save();return
    if op=='rate':
        o=Deal.objects.get(pk=pk,owner=u,state='Completed')
        need(not o.data.get('rating') and int(b['stars']) in range(1,6))
        o.data['rating']=int(b['stars'])
        o.save(update_fields=['data'])
        return
    need(op=='deal')
    o=Deal.objects.get(pk=pk);x=o.item
    side='buyer' if u==o.owner else 'seller'
    need(u in [o.owner,x.owner] and o.state not in ['Completed','Cancelled'])
    if cmd=='Cancel':
        need(o.state!='Ready','Open a support case after dispatch')
        release(o,x)
        o.state='Cancelled'
    else:
        need(side==o.turn)
        if cmd=='Counter':
            need(o.state in ['Offer','Counter'] and x.data.get('negotiable')=='Yes')
            v=Decimal(b['amount'])
            need(0<v<100000000 and v.as_tuple().exponent>=-2)
            o.amount=v;o.state='Counter'
        elif cmd=='Schedule':
            need(o.state in ['Visit','Scheduled'] and b.get('when'))
            o.state='Scheduled';o.data['when']=b['when'][:100]
        elif cmd=='Offer':
            need(o.state=='Scheduled' and side=='buyer')
            o.amount=x.price;o.state='Offer'
        elif cmd=='Accept':
            need(o.state in ['Ordered','Offer','Counter','Regular'])
            if x.kind=='Dairy':
                need(x.data.get('expiry',str(localdate()))>=str(localdate()) and x.data.get('date',str(localdate()))==str(localdate()),'Stock has expired. Cancel this order.')
            if not o.reserved:
                need(active(x) and x.stock>=o.quantity,'Unavailable')
                x.stock-=o.quantity;o.reserved=True
                if x.kind=='Cows': x.state='Reserved'
            o.state='Accepted'
        elif cmd=='Ready':
            need(o.state=='Accepted' and side=='seller')
            o.state='Ready'
        elif cmd=='Complete':
            need(o.state=='Ready' and side=='buyer')
            o.state='Completed';o.reserved=False
            if x.kind=='Cows': x.state='Sold'
        else: need(False)
        o.turn='seller' if o.state=='Accepted' or side=='buyer' else 'buyer'
    x.save();o.save()
    event('Notice',f'{x.title} • {o.state}',x.owner if side=='buyer' else o.owner,x)

@never_cache
@require_POST
def api(req):
    try:
        payload=json.loads(req.POST['body'])
        if payload.get('op') in ['get','cart','checkout','deal','manage']:
            expire_orders()
        with transaction.atomic():
            result=execute(req,payload)
        return JsonResponse(result)
    except ValidationError as e: return JsonResponse({'error':e.messages[0]},status=400)
    except (IntegrityError,ValueError,KeyError,TypeError,ArithmeticError,AttributeError,OverflowError, LookupError) as e:
        return JsonResponse({'error':'Check your details and try again'},status=400)
    except ObjectDoesNotExist:
        return JsonResponse({'error':'Record unavailable'},status=404)
