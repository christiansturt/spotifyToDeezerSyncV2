# Spotify ↔ Deezer Liked/Favourite Sync

A small Python 3.12 application that synchronises:

- Spotify **Liked Songs** ↔ Deezer **Favourite Tracks**
- Deezer favourites that are missing from Spotify are added to Spotify
- Spotify liked songs that are missing from Deezer are added to Deezer

The application uses:

- the official Spotify Web API with OAuth 2.0 + PKCE
- Deezer's web player's authenticated Pipe GraphQL API via `deezer-python-gql`
- fuzzy matching as a fallback when an exact ISRC/artist/title match is not available

> **Important:** Deezer does not provide ordinary developer API keys to new individual developers. This application therefore uses your Deezer browser session's `arl` cookie. This is an unofficial integration and could stop working if Deezer changes its internal API.

## Requirements

- Windows, macOS or Linux
- Python **3.12**
- A Spotify account
- A Spotify Developer application
- A Deezer account
- A modern browser where you can log into Deezer

## 1. Create the Spotify application

Go to the Spotify Developer Dashboard:

https://developer.spotify.com/dashboard

Create an application, or use an existing application.

For this program, set the Redirect URI to:

```text
http://127.0.0.1:8765/callback
```

Do **not** use `localhost`.

Spotify's current OAuth requirements use Authorization Code with PKCE for this type of local application. The required library scopes are:

```text
user-library-read
user-library-modify
```

If Spotify asks you to add these scopes manually, the program requests them automatically during login.

Spotify also currently requires Development Mode app owners to have an active Premium subscription.

## 2. Install the program

Open a terminal/PowerShell in this directory.

### Windows

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell refuses to run the activation script, you can instead use:

```powershell
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Linux/macOS

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 3. Configure Spotify

Copy:

```text
.env.example
```

to:

```text
.env
```

Then put your Spotify Client ID in it:

```text
SPOTIFY_CLIENT_ID=xxxxxxxxxxxxxxxxxxxxxxxx
```

Do not put your Spotify Client Secret in the file. This application deliberately uses PKCE and does not need the client secret.

## 4. Get your Deezer ARL cookie

You must be logged into Deezer in your normal browser.

The `arl` value is a Deezer authentication cookie. Treat it like a password. **Do not send it to anybody or commit it to Git.**

### Chrome / Edge

1. Log into Deezer.
2. Open Deezer in the browser.
3. Press `F12` to open Developer Tools.
4. Open **Application**.
5. Select **Cookies** and the Deezer site.
6. Find the cookie named:

   ```text
   arl
   ```

7. Copy its value.

The exact Developer Tools layout varies between Chrome/Edge versions. You can also use the browser's storage/cookie inspector.

Put the value in `.env`:

```text
DEEZER_ARL=your_arl_value_here
```

Do not include quotation marks.

If you are using a Deezer Family profile, the ARL normally belongs to the Family account used to authenticate. The underlying library supports selecting a loggable Family profile if required, but the basic application does not currently expose that option.

## 5. Test authentication

Run:

```powershell
python main.py status
```

You should see something similar to:

```text
Spotify: logged in as Christian
Deezer: logged in as Christian
Deezer favourites: 1234
Spotify liked songs: 1187
```

If Spotify is not authenticated, the program opens a browser window. Authorise the application and it will save the refresh token locally.

The Spotify token is stored in:

```text
.spotify_token.json
```

This file is also ignored by Git.

## 6. Preview a synchronisation

Always start with a dry run:

```powershell
python main.py sync --dry-run
```

Nothing is changed.

Example:

```text
Spotify liked songs: 1187
Deezer favourite tracks: 1234

Already matched: 1129

Deezer -> Spotify
  Exact matches:       71
  Fuzzy matches:       12
  Would add:            83
  Unmatched:            10

Spotify -> Deezer
  Exact matches:       43
  Fuzzy matches:        8
  Would add:            51
  Unmatched:            6
```

## 7. Run the synchronisation

When you are happy with the dry run:

```powershell
python main.py sync
```

The program asks for confirmation before making changes.

Spotify additions are made in batches using the current Spotify library endpoint.

Deezer additions use the Deezer favourite-track mutation.

## Matching

The program deliberately does not blindly take the first search result.

It tries, in order:

1. ISRC exact match
2. Normalised artist + title
3. Artist + title fuzzy match
4. A conservative fuzzy match threshold

Album information is used as an additional signal where available.

A match below the confidence threshold is not automatically added.

This is important for tracks such as:

```text
Song
Song (Live)
Song (Remastered)
Song (Acoustic)
Song (Radio Edit)
Song (feat. ...)
```

## Local match cache

Successful matches are saved in:

```text
data/matches.json
```

This prevents the program repeatedly searching for tracks it has already matched.

The cache is only an optimisation; it does not replace checking the current Spotify/Deezer favourite state.

## Reports

A sync report is written to:

```text
data/last_sync.json
```

and a human-readable log is written to:

```text
data/sync.log
```

## Useful commands

Show help:

```powershell
python main.py --help
```

Check authentication:

```powershell
python main.py status
```

Show the number of tracks without modifying anything:

```powershell
python main.py status
```

Dry-run:

```powershell
python main.py sync --dry-run
```

Real synchronisation:

```powershell
python main.py sync
```

Clear the saved Spotify OAuth token and authenticate again:

```powershell
python main.py spotify-login
```

## Security

The following files contain credentials or session information and should never be committed:

```text
.env
.spotify_token.json
data/
```

The Deezer `arl` cookie is particularly sensitive. Anyone possessing a valid ARL may be able to access the associated Deezer account session.

If your ARL stops working, obtain a fresh cookie from your browser and replace `DEEZER_ARL` in `.env`.

## Limitations

### Deezer

This application relies on Deezer's internal Pipe GraphQL API rather than a public developer API. It is therefore dependent on the implementation used by Deezer's web player and by `deezer-python-gql`.

### Spotify

Spotify changed its Web API library endpoints in February 2026. This application uses the current generic:

```text
GET  /me/library
PUT  /me/library
GET  /me/library/contains
```

style endpoints for library operations where appropriate.

### Matching

No automated music matcher can guarantee that two catalogue entries are the same recording. The application therefore favours false negatives over adding the wrong recording.

## Project files

```text
spotify_deezer_sync/
    main.py
    spotify.py
    deezer.py
    matcher.py
    storage.py
    requirements.txt
    .env.example
    .gitignore
    README.md
    data/
```

# First run: download and cache both libraries
python main.py sync --dry-run --refresh

# Subsequent runs: use the local caches
python main.py sync --dry-run

# Refresh both libraries when you want to check for changes
python main.py sync --dry-run --refresh

# Spotify → Deezer Favourites Sync

A Python script to synchronise liked tracks from Spotify to Deezer.

The sync is **one-way**: Spotify liked songs are checked against Deezer favourites, and tracks missing from Deezer can be added. Nothing is removed from either service.

## Requirements

- Python 3.12
- A Spotify account
- A Deezer account
- A Spotify `sp_dc` cookie
- A Deezer ARL cookie

## Initial setup

Open PowerShell and navigate to the project directory:

```powershell
cd C:\Users\User\OneDrive\Documents\python\soptifyDeezerSyncV2
```

Activate the Python virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell prevents script execution, you can activate it for the current session with:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Install dependencies if necessary:

```powershell
pip install -r requirements.txt
```

## Authentication configuration

### Spotify

The Spotify authentication cookie is stored in:

```text
spotify_cookie.txt
```

The file should contain the Spotify `sp_dc` cookie value.

### Deezer

The Deezer authentication cookie (ARL) is stored in the `.env` file:

```text
DEEZER_ARL=your_deezer_arl_value
```

**Important:** Never commit `spotify_cookie.txt` or `.env` to Git. Both contain sensitive authentication credentials.

## Checking account access

To check that both services are accessible:

```powershell
python main.py status
```

This displays the Spotify username, number of liked Spotify tracks, Deezer account ID and number of Deezer favourite tracks.

## Running a synchronisation

### 1. Dry run (recommended)

Always start with a dry run:

```powershell
python main.py sync --dry-run
```

This:
- Loads the cached Spotify and Deezer libraries, downloading them if necessary.
- Checks Spotify tracks against Deezer favourites.
- Uses cached matches and previous search results where available.
- Searches Deezer for tracks that cannot be matched locally.
- Displays tracks that would be added.
- Does **not** add anything to Deezer.

### 2. Actual synchronisation

Once you are happy with the dry-run results:

```powershell
python main.py sync
```

The script will display the proposed additions and ask for confirmation before adding them to Deezer.

## Cache management

The script maintains local caches to avoid repeatedly downloading libraries and searching Deezer.

The `data` directory contains:

| File | Purpose |
|---|---|
| `spotify.json` | Cached Spotify liked tracks |
| `deezer.json` | Cached Deezer favourite tracks |
| `matches.json` | Known Spotify-to-Deezer track matches |
| `search_results.json` | Cached Deezer search results, including unsuccessful searches |
| `last_sync.json` | Report from the last synchronisation |
| `sync.log` | Synchronisation log |

### Using cached data

The normal command:

```powershell
python main.py sync --dry-run
```

uses the existing caches where possible.

### Refreshing the libraries

To download the latest Spotify liked songs and Deezer favourites:

```powershell
python main.py sync --dry-run --refresh
```

This refreshes the two library caches before matching.

### Clearing cached search results

If you want the script to retry searches that previously found no match, delete:

```text
data\search_results.json
```

The next synchronisation will search those tracks again.

Be aware that this can result in many additional Deezer requests.

## Deezer rate limiting

Deezer may return HTTP 429 if too many searches are made in a short period.

The script includes:
- A 2-second delay before each Deezer search.
- Automatic retries when HTTP 429 is encountered.
- Increasing retry waits of 60, 120 and 240 seconds.
- Saving progress before waiting or stopping.

If the rate limit persists after the retries, the script stops. Run the synchronisation again later; completed searches and cached results should be reused.

## Typical workflow

For normal use:

```powershell
# Activate environment
.\.venv\Scripts\Activate.ps1

# Check service access
python main.py status

# Preview changes
python main.py sync --dry-run

# Perform synchronisation
python main.py sync
```

Occasionally, refresh the libraries:

```powershell
python main.py sync --dry-run --refresh
```

## Notes

- Synchronisation is one-way: Spotify → Deezer.
- Existing Deezer favourites are not removed.
- Dry-run mode never adds tracks.
- Search results are cached to minimise repeated API requests.
- If you change authentication credentials, update the relevant local configuration file.
- Keep `.env` and `spotify_cookie.txt` private.