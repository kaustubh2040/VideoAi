# Connect your YouTube channel (v4.0)

Once this is set up, **4 · Review & upload → ✅ Approve & upload to YouTube** sends the video straight to your
channel with the right settings. Setup takes about 10 minutes, once. Every step happens in your own Google account.

## 1. Create your own Google Cloud app (free)

1. Open https://console.cloud.google.com/ and sign in with the Google account that owns your channel.
2. Top bar → project picker → **New project** → name it e.g. *Shorts Studio* → Create.
3. **APIs & Services → Library** → search **YouTube Data API v3** → **Enable**.
4. **Google Auth Platform → Branding**: app name (e.g. *Shorts Studio*), your email as support and developer
   contact → Save.
5. **Audience**: user type **External**. Under **Test users → Add users**, add the Google account that owns the
   channel (the same one).
6. **Clients → Create client** → application type **Desktop app** → Create → **Download JSON**.

## 2. Connect in the dashboard

1. Start the studio (`START_STUDIO.bat`) and open the tab **5 · YouTube channel**.
2. Upload the JSON file you downloaded (the studio checks it is a *Desktop app* client and saves it as
   `client_secret.json`; it is never uploaded to GitHub).
3. Click **🔗 Connect my channel**. A Google tab opens: pick your account, then the channel (brand accounts are
   listed there), and allow access. Google says *"Google hasn't verified this app"* because the app is yours and
   private: click **Continue**.
4. The tab shows **Connected to <your channel>**. Uploads are now on.

**Every 7 days?** While your Google app is in **Testing**, Google ends the connection after 7 days. The studio
tells you, and one click on Connect fixes it. To avoid this, open **Audience → Publish app** in Google Cloud.
For a personal app Google may still show the "unverified" screen; that is fine for your own channel. If the
Publish button is not available for your project, keep reconnecting weekly.

## 3. Upload settings (same tab)

| Setting | Default | Why |
|---|---|---|
| When it goes public | **Schedule** at your next publish time (`[schedule] publish_times`) | Shorts are pushed to viewers in the first hours; post when your audience is online (YouTube Studio → Analytics → Audience → *When your viewers are on YouTube*), then adjust the times. |
| Series playlist | empty | One playlist per series (e.g. *इतिहास के अनसुने किस्से*) gives viewers the next video to binge and helps suggestions. Created once, public. |
| Question as first comment | on | Seeds the conversation. YouTube's API cannot pin comments: open the video in the YouTube app → comment ⋮ → **Pin**. If YouTube refuses comments while the video is still scheduled, the dashboard shows **💬 Post the question comment now** for later. |
| English title + description | on | Hindi stays the main language; viewers whose YouTube is in English see the English title, so you also show up for English searches. |
| Notify subscribers | on | |
| Category | Education | Matches the channel. |
| Always on | — | **Altered or synthetic content = Yes** (realistic AI pictures must be disclosed; the label itself does not reduce reach or earnings), **Made for kids = No**, Hindi as video and audio language. |

## 4. What happens when you click Approve & upload

1. If the video **failed QA**, the button stays off until you tick *"I checked the problems and want to upload
   anyway"*. The override and the problems are saved in `meta.json`.
2. Upload with title, description (sources, credits, AI disclosure), tags, category, languages, English
   localisation and the synthetic-media flag. A progress bar shows the upload.
3. Added to your playlist, question comment posted.
4. The link appears under the video.

## Quota and limits (checked 12 December 2026)

- Every Google Cloud project gets **100 uploads a day** in a separate bucket, plus 10,000 units a day for
  everything else. One video with playlist and comment uses about 100-150 units.
- Since **2 November 2026**, videos uploaded from unverified projects are **no longer locked to private**
  (YouTube Data API revision history). An audit is only needed for more quota.
- Not possible through the API: pinning a comment, Shorts "related video" links, the Shorts thumbnail frame.
  Do these in the YouTube app if you want them.

## What really ranks a Short

No upload setting makes YouTube rank a video higher. Shorts are pushed by how viewers react in the first
seconds and minutes: **viewed vs. swiped away** (around 70% is excellent), **average % viewed** (above 70%),
replays, likes, comments, shares and subscriptions. The studio's job is to make that likely: a specific hook in
the first second, an open question by scene 3, a twist in the middle, a payoff and a question or loop at the
end, real value, and no repeated template. Metadata (title, description, hashtags, English localisation,
playlist) helps search and suggestions, and is set correctly for you.

## Disconnect

Tab 5 → **Disconnect** removes the connection from this PC and asks Google to revoke it. You can also remove
access at https://myaccount.google.com/permissions.
