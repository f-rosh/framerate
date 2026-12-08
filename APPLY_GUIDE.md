# Friends + Notifications + Settings patch
1. Unzip over your project (replace files). Your db.sqlite3 and .env are NOT included.
2. python manage.py migrate   (adds accounts 0002 settings fields + new social app tables)
3. python manage.py runserver, then Ctrl+Shift+R in the browser.
New: Friends page (/friends/), bell notifications + /notifications/, Settings (/settings/), follow button + counts + privacy on profiles.
