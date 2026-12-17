const phrases=`Home|मुख्यपृष्ठ|होम
Browse|शोधा|देखें
Listings|जाहिराती|लिस्टिंग
Sales|विक्री|बिक्री
Messages|संदेश|संदेश
Orders|ऑर्डर|ऑर्डर
Saved|जतन केलेले|सहेजे गए
Seller|विक्रेता|विक्रेता
Buyer|खरेदीदार|खरीदार
Dairy|दुग्धजन्य पदार्थ|डेयरी
Cows|गायी|गाय
Equipment|उपकरणे|उपकरण
Marketplace|बाजार|बाज़ार
Search|शोधा|खोजें
Search cows, dairy or equipment|गायी, दूध किंवा उपकरणे शोधा|गाय, दूध या उपकरण खोजें
Sign in|प्रवेश करा|लॉग इन
Register|नोंदणी|पंजीकरण
Shop by category|प्रकारानुसार खरेदी|श्रेणी चुनें
Latest listings|नवीन जाहिराती|नई लिस्टिंग
Create account|खाते तयार करा|खाता बनाएँ
Full name|पूर्ण नाव|पूरा नाम
Email address|ईमेल|ईमेल
Mobile number|मोबाईल क्रमांक|मोबाइल नंबर
Password|पासवर्ड|पासवर्ड
Repeat password|पासवर्ड पुन्हा टाका|पासवर्ड दोहराएँ
Send code|कोड पाठवा|कोड भेजें
Verify|पडताळणी करा|सत्यापित करें
Continue →|पुढे →|आगे →
← Back|← मागे|← पीछे
Save & exit|जतन करून बाहेर पडा|सहेजें और बाहर जाएँ
Saved ✓|जतन झाले ✓|सहेजा गया ✓
Seller overview|विक्री आढावा|बिक्री विवरण
+ Create listing|+ जाहिरात द्या|+ लिस्टिंग बनाएँ
Find near you|जवळपास शोधा|आसपास खोजें
Active listings|सक्रिय जाहिराती|सक्रिय लिस्टिंग
Open orders|चालू ऑर्डर|खुले ऑर्डर
Sales this month|या महिन्यातील विक्री|इस महीने की बिक्री
Needs attention|लक्ष द्या|ध्यान दें
Recent listings|अलीकडील जाहिराती|हाल की लिस्टिंग
What are you selling?|काय विकत आहात?|क्या बेच रहे हैं?
Cow|गाय|गाय
Heifer|कालवड|बछिया
Which breed?|कोणती जात?|कौन सी नस्ल?
Approximate age|अंदाजे वय|अनुमानित उम्र
Unknown|माहीत नाही|पता नहीं
Yes|होय|हाँ
No|नाही|नहीं
Other|इतर|अन्य
Optional|ऐच्छिक|वैकल्पिक
Milk & health|दूध आणि आरोग्य|दूध और स्वास्थ्य
Currently giving milk?|सध्या दूध देते का?|अभी दूध देती है?
Litres per day • morning + evening|दररोज लिटर • सकाळ + संध्याकाळ|रोज़ लीटर • सुबह + शाम
Last calving|शेवटचे वेत|पिछला ब्यांत
Pregnant?|गाभण आहे का?|गर्भवती है?
Vaccinated?|लसीकरण झाले आहे का?|टीकाकरण हुआ है?
Known health problems?|आरोग्याच्या समस्या?|स्वास्थ्य समस्या?
Calf included?|वासरू सोबत आहे का?|बछड़ा साथ है?
Front|समोरून|सामने से
Left|डावी बाजू|बाईं ओर
Right|उजवी बाजू|दाईं ओर
Rear|मागून|पीछे से
Photos|फोटो|तस्वीरें
＋ Add photo|＋ फोटो जोडा|＋ फोटो जोड़ें
Take photo|फोटो काढा|फोटो लें
Choose from gallery|गॅलरीतून निवडा|गैलरी से चुनें
Price & location|किंमत आणि ठिकाण|कीमत और स्थान
Price per selling unit (₹)|प्रति नग किंमत (₹)|प्रति इकाई कीमत (₹)
State|राज्य|राज्य
District|जिल्हा|जिला
Village or town|गाव किंवा शहर|गाँव या शहर
Pickup|स्वतः घेऊन जा|खुद ले जाएँ
Delivery|घरपोच|डिलीवरी
Review|तपासा|समीक्षा
Submit for review|तपासणीसाठी पाठवा|समीक्षा के लिए भेजें
Milk|दूध|दूध
Curd|दही|दही
Butter|लोणी|मक्खन
Ghee|तूप|घी
Equipment type|उपकरणाचा प्रकार|उपकरण का प्रकार
Add to cart|कार्टमध्ये टाका|कार्ट में जोड़ें
Buy now|आता खरेदी करा|अभी खरीदें
Sign out|बाहेर पडा|लॉग आउट
All|सर्व|सभी
Filters|गाळणी|फ़िल्टर
Profile & address|प्रोफाइल आणि पत्ता|प्रोफ़ाइल और पता
Help & support|मदत|सहायता`
function translate(root){
 if(lang=='EN'){document.documentElement.lang='en';return}
 const ix=lang=='मराठी'?1:2,dict=Object.create(null);
 document.documentElement.lang=ix==1?'mr':'hi';
 (phrases+'\n'+moreTranslations).split('\n').forEach(l=>{let v=l.split('|');dict[v[0]]=v[ix]})
 let w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT)
 while(w.nextNode()){let n=w.currentNode,k=n.nodeValue.trim();let base=k.replace(/ ✓$/,'').replace(/^(?:✓|[1-5]) /,'')
 if(dict[k]||dict[base])n.nodeValue=n.nodeValue.replace(dict[k]?k:base,dict[k]||dict[base])
 else if(/^Step [1-5] of 5$/.test(k))n.nodeValue=(ix==1?'टप्पा ':'चरण ')+k[5]+' / 5'
 else if(/^\d+ results$/.test(k))n.nodeValue=k.split(' ')[0]+(ix==1?' निकाल':' परिणाम')}
 root.querySelectorAll('[placeholder]').forEach(n=>{if(dict[n.placeholder])n.placeholder=dict[n.placeholder]})
}
