SUPERIOR GROUP OF COLLEGES - EXAM OFFICE (LIVE VERSION)
=======================================================
Ye version server + database (SQLite) par chalta hai. Admin jo data daale,
wo har device par login karne ke baad nazar aata hai.

FOLDER
  app.py            server aur database
  static/index.html poora website (logo ke sath)
  requirements.txt  zaroori packages
  exam_office.db    pehli baar chalane par khud ban jata hai (aap ka sara data)

PEHLA LOGIN (foran badal do!)
  Admin:   admin / admin123
  Teacher: teacher / teacher123
  Student: roll number 101, password 101
  Login ke baad "My profile" se admin aur teacher ka password badlo.
  Live karne se pehle admin ka password chunna ho to server start karne se
  pehle ye set karo:  ADMIN_PASSWORD=aap-ka-password

SAMPLE DATA HATANA
  Admin -> Backup -> "Clear all data". Phir apne students/classes daalo.

-------------------------------------------------------
RASTA 1: Apne laptop par (competition mein sab se aasan)
-------------------------------------------------------
1. Python 3.9+ install karo (python.org).
2. Is folder mein Command Prompt kholo:
       pip install -r requirements.txt
       python app.py
3. Browser mein kholo:  http://localhost:5000
4. Dusre phone/laptop (usi Wi-Fi par) is computer ka IP daal kar kholo:
       http://192.168.x.x:5000
   (IP maloom karne ke liye Command Prompt mein  ipconfig  likho.)
   Admin ke phone se daala hua data judges ke phone par bhi nazar aayega.
   Computer on aur server chalta hona chahiye.

-------------------------------------------------------
RASTA 2: Internet par free (PythonAnywhere.com)
-------------------------------------------------------
1. pythonanywhere.com par free "Beginner" account banao.
2. Files tab -> naya folder "exam_office" -> app.py, requirements.txt aur
   static/index.html (folder static bana kar) upload karo.
3. Web tab -> "Add a new web app" -> Manual configuration -> Python 3.10+.
4. Web tab mein WSGI configuration file kholo, saara code hata kar ye likho
   (USERNAME ki jagah apna username):

       import os, sys
       path = '/home/USERNAME/exam_office'
       if path not in sys.path: sys.path.insert(0, path)
       os.environ['ADMIN_PASSWORD'] = 'yahan-apna-password'
       from app import app as application

5. Reload dabao. Aap ki website:  https://USERNAME.pythonanywhere.com
   Ye HTTPS par chalti hai aur data (exam_office.db) wahin save rehta hai.
6. Free account ko har 3 mahine mein Web tab par "Run until 3 months from
   today" dabana parta hai, warna band ho jata hai.

Note: Render/Heroku ki free service mein disk khali ho jati hai, is liye
SQLite ka data wahan ur sakta hai. PythonAnywhere ya paid disk istemal karo.

-------------------------------------------------------
SECURITY
-------------------------------------------------------
- Passwords server par hashed save hote hain aur kisi ko dikhte nahi.
- Student ko sirf apna data milta hai. Teacher sirf apne subjects ke marks
  badal sakta hai (aur lock hone par nahi). Baqi sab sirf admin kar sakta hai.
- 5 galat password ke baad 1 minute ka wait lagta hai.
- Hamesha HTTPS wali jagah (PythonAnywhere) par live karo.
- Backup page se waqt waqt par backup copy kar lo (passwords is mein nahi aate).
