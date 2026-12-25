# Putting the site on PythonAnywhere

Replace `YOURNAME` with your PythonAnywhere username. Your own domain needs a paid plan;
a free account can run the site at `YOURNAME.pythonanywhere.com`.

## 1. Upload

1. On your computer, make the upload file:
   `python deploy/make_upload.py --first`
   It creates `praja-first-upload.zip`. The file holds your database, photos and secret key,
   so upload it to PythonAnywhere only. Never email it or put it on GitHub.
2. On PythonAnywhere, open **Files** and upload `praja-first-upload.zip`.
3. Open **Consoles**, start a **Bash** console and run these one at a time:

   ```bash
   unzip praja-first-upload.zip -d praja-prathinidhi
   mkvirtualenv --python=/usr/bin/python3.13 praja
   pip install -r praja-prathinidhi/requirements.txt
   rm praja-first-upload.zip
   ```

## 2. Create the web app

1. Open **Web** and click **Add a new web app**.
2. Choose **Manual configuration** (not "Flask"), then **Python 3.13**.
3. In **Virtualenv**, enter `praja`.
4. Click the **WSGI configuration file** link. Delete everything in it, paste all of
   `deploy/pythonanywhere_wsgi.py`, and save.
5. Back on **Web**, turn on **Force HTTPS** and reload the web app (button at the top).
6. Open `https://YOURNAME.pythonanywhere.com`. Your admin login is the same as before.
7. Sign in and choose **Delete sample data** on the Overview page.

If you see an error page, open the **error log** linked on the Web tab. The last lines say why.

## 3. Connect prajaprathinidhi.com

1. On **Web**, click the pencil next to the web app's name and change it to
   `www.prajaprathinidhi.com`. A **DNS setup** section appears with a CNAME value
   such as `webapp-1234.pythonanywhere.com`.
2. Where you bought the domain, open its DNS settings and add a record:
   type `CNAME`, name `www`, value as shown in step 1. If a `www` record already exists, change that one.
3. In the same place, set up a redirect (forwarding) from `prajaprathinidhi.com`
   to `https://www.prajaprathinidhi.com`.
4. Wait until the Web tab stops warning about the CNAME. This can take a few hours.
5. On **Web**, under **Security**, click the pencil next to **HTTPS certificate**, choose
   **Auto-renewed Let's Encrypt certificate** and save.
6. Check that **Force HTTPS** is on, then reload the web app.
7. Check that the WSGI configuration file still has the contents from part 2. If not, paste them again.

Signing in and sending forms work only over HTTPS, so test them after step 6.

## Later updates

From now on the live site has the real data. Do not upload the `--first` file again:
it would replace the live data with the copy on your computer.

1. `python deploy/make_upload.py` creates `praja-update.zip`, which holds code only.
2. Upload it under **Files**, then run in a Bash console:

   ```bash
   unzip -o praja-update.zip -d praja-prathinidhi
   ```
3. Reload the web app on the **Web** tab.

## Backups

Run this in a Bash console now and then, and download the file from **Files**:

```bash
cd ~/praja-prathinidhi && zip -r ~/praja-backup.zip instance
```
