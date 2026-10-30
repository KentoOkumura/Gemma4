# The submission with directory entries fails

- archived_at: 2026-10-26T10:37:10Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752282

- Author: Victor Paslay
- Posted: 2026-10-24T08:09:46.638Z
- Votes: 2

<p>Please, be advised that if you archive your submission with directory entries - your submission will fail in an hour without any explanation. Already lost two submissions. The proper command to execute zip inside your submission folder should be:
<code>zip -D -X -r ../submission.zip .</code>
If you skip <code>-D</code> argument (without directory entries) - your submission may fail.</p>
<p><img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F525226%2Ff8536ecbedbf40d1c7be9e9bce869770%2FScreenshot%20from%202026-10-24%2011-10-03.png?generation=1792829440272203&amp;alt=media" alt=""></p>

