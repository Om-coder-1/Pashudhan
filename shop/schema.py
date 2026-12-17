from decimal import Decimal
from datetime import date
from django.utils.timezone import localdate
from django.core.exceptions import ValidationError

KINDS=['Cows','Dairy','Equipment']
YG='Yes|No|Unknown'
OTHER='Other'
def schema(k,d):
    fields=[]
    def f(step,key,label,options='text',req=True):
        fields.append(dict(step=step,key=key,label=label,options=options,required=req))
    def a(*args): f(0,*args)
    def b(*args): f(1,*args)
    def c(*args): f(3,*args)
    photos=['Product']
    if k=='Cows':
        a('animal','What are you selling?','Cow|Heifer')
        a('breed','Which breed?','Gir|Sahiwal|Jersey|Jersey Cross|HF Cross|Holstein Friesian|Red Sindhi|Tharparkar|Rathi|Kankrej|Hariana|Ongole|Deoni|Khillari|Indigenous|Crossbreed|Other|Unknown')
        if d.get('breed')=='Other': a('other','Breed name')
        a('age','Approximate age','Under 1 year|1–2 years|2–3 years|3–4 years|4–5 years|5–6 years|6–8 years|8+ years|Unknown')
        a('weight','Weight (kg)','number',False)
        a('colour','Colour','text',False)
        photos=['Front','Left','Right','Rear']
        if d.get('animal')=='Cow':
            b('milk','Currently giving milk?','Yes|Dry|Unknown')
            if d.get('milk')=='Yes':
                b('yield','Litres per day • morning + evening','estimate')
                b('peak','Previous peak (L/day)','number',False)
                b('fat','Tested fat %','number',False)
            b('calved','Last calving','Under 1 month|1–3 months|3–6 months|6–9 months|9–12 months|12+ months|Unknown')
            b('births','Number of calvings','estimate')
            b('calf','Calf included?','Yes|No')
            if d.get('calf')=='Yes':
                b('calfage','Calf age in months','estimate')
                b('sex','Calf sex','Male|Female|Unknown')
                photos.append('Calf')
        b('pregnant','Pregnant?',YG)
        if d.get('pregnant')=='Yes': b('months','Months pregnant','estimate')
        b('health','Known health problems?','None known|Under treatment|Known issue|Unknown')
        if d.get('health') in ['Under treatment','Known issue']:
            b('problem','What needs attention?','+Walking|Feeding|Udder|Injury|Skin|Treatment|Other')
        b('vaccinated','Vaccinated?',YG)
        b('feed','Feed','+Grass|Fodder|Concentrate|Grazing',False)
        b('behaviour','Temperament','Calm|Active|Difficult to handle',False)
        b('deworm','Dewormed?',YG,False)
    elif k=='Dairy':
        a('product','Dairy product','Milk|Curd|Paneer|Ghee|Butter|Buttermilk|Cheese|Lassi|Khoya|Cream|Other')
        t=d.get('product')
        if t=='Other': a('other','Product name')
        a('source','Confirm milk source','Cow milk|')
        a('pack','Packaging','Loose|Packaged')
        a('size','Quantity in one selling unit','number')
        a('unit','Measure','mL|L' if t in ['Milk','Lassi','Buttermilk'] else 'g|kg|mL|L' if t in ['Ghee','Cream','Other'] else 'g|kg')
        b('variant','Preparation or variant',{'Butter':'Salted|Unsalted','Paneer':'Plain|Flavoured','Curd':'Plain|Sweet|Flavoured','Buttermilk':'Plain|Salted|Masala','Lassi':'Sweet|Salted|Flavoured','Cheese':'Block|Slices|Cubes|Other'}.get(t,'text'),False)
        b('storage','Storage','Refrigerated|Frozen|Cool dry place|Other')
        if d.get('storage')=='Other': b('storageNote','Storage instructions')
        if t=='Milk':
            b('treatment','Milk treatment','Raw|Pasteurised|Other|Unknown')
            b('supply','Supply','One-time|Daily|Selected days')
            if d.get('supply')=='Selected days': b('days','Supply days','+Mon|Tue|Wed|Thu|Fri|Sat|Sun')
            b('session','Session','Morning|Evening|Both')
            if d.get('supply') in ['Daily','Selected days']: b('capacity','Usual daily litres','number')
            if d.get('pack')=='Loose':
                b('date','Collection date','date')
                b('time','Collection time','time')
            for key in ['Fat','SNF']: b(key,'Tested '+key+' %','number',False)
        if t!='Milk' or d.get('pack')=='Packaged':
            b('made','Prepared or packed','date')
            b('mark','Date marking','Use by|Best before')
            b('expiry','Date on label or declared cutoff','date')
        if d.get('pack')=='Packaged':
            photos.append('Label')
            b('brand','Producer or brand')
            b('batch','Batch code','text',False)
            b('mrp','MRP (₹)','number',False)
        b('ingredients','Ingredients and allergens','text',d.get('pack')=='Packaged' or t!='Milk')
        c('minimum','Minimum units per order','integer',False)
    else:
        a('product','Equipment type','Tractor|Power tiller|Rotavator|Cultivator|Plough|Water pump|Milking machine|Chaff cutter|Grinder|Sprayer|Harvester|Thresher|Seed drill|Planter|Separator|Milk can|Tank|Irrigation|Hand tools|Other')
        t=d.get('product')
        if t=='Other': a('other','Equipment name')
        a('brand','Brand, Local or Unknown')
        a('model','Model','text',False)
        a('condition','Condition','New|Used|Refurbished')
        if d.get('condition') in ['Used','Refurbished']:
            a('age','Age','Under 1 year|1–2 years|2–5 years|5–10 years|10+ years|Unknown')
        a('year','Manufacture year','integer',False)
        a('unit','Selling unit','Piece|Set|Kit')
        b('working','Working status','Working|Minor repair|Major repair|Not working|Not tested')
        b('damage','Visible damage?',YG)
        b('missing','Missing parts?',YG)
        if d.get('damage')=='Yes' or d.get('missing')=='Yes' or d.get('working') in ['Minor repair','Major repair','Not working']:
            b('problem','Known problems','+Body|Motor|Electrical|Rust|Leak|Wear|Missing parts|Other')
            b('part','Affected part')
        labels=[
        ('Tractor|Power tiller','HP*,Drive*,Fuel,Hours,Tyre condition,Registration available,Implements'),
        ('Rotavator|Cultivator|Plough','Width*,Compatible HP*,Blades or tines,Attachment,Gearbox'),
        ('Water pump','Pump type*,Power source*,Power rating*,Phase,Pipe size,Discharge,Head'),
        ('Milking machine','Operating mode*,Buckets*,Capacity*,Animals at once,Power,Material'),
        ('Chaff cutter|Grinder','Operating mode*,Power,Kg per hour,Blades,Motor included'),
        ('Sprayer','Tank litres*,Power source*,Battery'),
        ('Harvester|Thresher','Crops*,Width,Hours'),
        ('Planter|Seed drill','Rows,Crops*,Compatible HP*'),
        ('Separator','Capacity*,Power,Material'),('Tank|Milk can','Capacity*,Material*,Lid or insulation'),
        ('Irrigation','Pipe size*,Length,Fittings'),('Hand tools','Size,Material,Pieces')]
        for group,details in labels:
            if t in group.split('|'):
                for label in details.split(','):
                    name=label.rstrip('*')
                    b(name,name+(' or Unknown' if '*' in label else ''),'text','*' in label)
        b('accessories','Accessories and service history','text',False)
        for key in ['Invoice','Warranty']: b(key,key+' available?',YG,False)
        if t not in ['Hand tools','Milk can','Other']: photos+=['Side','Components']
        if d.get('damage')=='Yes': photos.append('Damage')
    if 'Other' in str(d.get('problem','')): b('details','Describe the issue')
    c('price','Price per selling unit (₹)','number')
    if k!='Cows': c('stock','Units available','integer')
    if k!='Dairy':
        c('negotiable','Open to offers?','Yes|No')
        c('visit','Inspection or demo','By appointment|Available|Unavailable')
    c('delivery','Pickup or delivery?','Pickup|Delivery|Both' if k!='Cows' else 'Buyer arranges|Seller arranges|Discuss')
    if d.get('delivery') in ['Delivery','Both','Seller arranges']:
        c('fee','Delivery fee per order (₹)','fee')
        c('area','Delivery area')
    for key in ['Village','District','State']: c(key,key+' or town' if key=='Village' else key)
    c('areaPoint','Approximate location','geo',False)
    c('note','Additional note','text',False)
    return fields,photos

def validate(k,d):
    fields,slots=schema(k,d)
    result={}
    for f in fields:
        key=f['key']
        v=str(d.get(key,'')).strip()
        typ=f['options']
        def fail(): raise ValidationError('Check '+f['label'])
        if not v:
            if f['required']: fail()
            continue
        if len(v)>(400 if key=='ingredients' else 150): fail()
        if '|' in typ:
            if not set(v.split(',') if typ.startswith('+') else [v]) <= set(typ.lstrip('+').split('|')): fail()
        elif typ in ('integer','estimate','number','fee') and not (typ=='estimate' and v=='Unknown'):
            import re
            if not re.fullmatch(r'\d{1,8}'+(r'(\.\d{1,2})?' if typ!='integer' else ''),v): fail()
            if Decimal(v)<=0 and typ!='fee': fail()
            if Decimal(v)>{'months':10,'year':localdate().year,'yield':100,'fat':100,'SNF':100,'Fat':100}.get(key,99999999): fail()
        elif typ=='geo':
            try: lat,lng=map(float,v.split(','))
            except ValueError: fail()
            if not (-90<=lat<=90 and -180<=lng<=180): fail()
            v=','.join(f'{round(n*20)/20:.2f}' for n in (lat,lng))
        elif typ=='date':
            try: day=date.fromisoformat(v)
            except ValueError: fail()
            if (key=='expiry' and day<localdate()) or (key=='made' and day>localdate()) or (key=='date' and day!=localdate()): fail()
        elif typ=='time':
            from datetime import time
            from django.utils.timezone import localtime
            try:
                if time.fromisoformat(v)>localtime().time(): fail()
            except ValueError: fail()
        result[key]=v
    if int(result.get('minimum',1))>int(result.get('stock',1)): raise ValidationError('Minimum exceeds stock')
    return result,slots

def title(d):
    return ' '.join(str(d.get(i,'')) for i in ['breed','animal','brand','product','other','size','unit'] if d.get(i) and d[i] not in ['Unknown','Other']).strip()
