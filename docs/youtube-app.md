# Videos on the phone

**Videos** in the shortcuts row opens a page with big buttons for hands, and YouTube's own player beside them. The video comes straight from YouTube to the phone. The YouTube icon next to it still opens YouTube on the PC.

Links work at once: **Play a link**, then paste or type one (watch, youtu.be, shorts or live). Subscriptions, playlists and search need the sign-in below.

## Sign in

You need a Google Cloud project of your own with **YouTube Data API v3** turned on, and a consent screen of type External, in testing, with yourself as test user. No API key is needed. Then, once:

1. In the Google Cloud console open **Google Auth Platform**, **Clients**, **Create client**.
2. Application type: **TVs and Limited Input devices**. Any name. Press **Create**.
3. Press **Download JSON** straight away. Google may not show the secret again.
4. On the phone: **Videos**, **Account**, **Use the file in Downloads**. The PC moves the file, `client_secret_….json`, from its Downloads folder to `senders`. You can also put it there yourself. Never share it. Git ignores it.
5. Press **Get a code**. Tap **Open google.com/device** with a finger, type the code there and approve. Google warns that the app is not verified. It is your own project.

The page continues by itself. Your password is only ever typed on Google's page.

**It lasts 7 days.** Google ends a sign-in 7 days after you approve it while the project is in testing. The page then says so and offers **Sign in again**, which takes a new code and no new file. To avoid that, **Publish app** under **Audience** ends testing. For an app with fewer than 100 users Google asks for no verification, but keeps its warning. Not tried here.

**Sign out** (Account, press twice) deletes the sign-in on the PC and takes it back at Google.

## What it does not do

- No Home recommendations. YouTube's API does not offer them.
- It cannot like, comment, subscribe or change anything. It asks for `youtube.readonly` only.
- The sign-in is for the lists. The player probably does not know who you are, so expect ads even with Premium, and nothing in your watch history: Safari blocks the cookies of a site inside another by default.
- Volume is on the phone's own buttons. A page can only mute.
- A video starts without sound until **Tap once for sound** is tapped with a real finger. After that, hands can mute and unmute. Phones do not count a tracked hand as a tap. The same goes for opening Google's page and for pasting.
- New videos come from up to 100 of your most active subscriptions, and are kept for half an hour. Search is limited by Google to 100 a day, so it only happens when you ask, and an answer is kept for an hour.

## By hand

The nearest button lights up and is the one a pinch presses. Pinch the timeline and slide to move through the video, and pinch the pictures and slide for the next six. A clap, thumb to pinky, or **Close** leaves the page. Meanwhile the PC's pictures are not loaded, and the live view for friends is dark.

YouTube allows nothing in front of its player, so the drawn hand passes behind it, its corners stay square, and a video pauses when you leave its page.

## How it is kept safe

- `POST /youtube` has the same checks as `/launch` and exists only with `control`. It takes a few fixed questions, never an address. The PC contacts only the Google addresses listed in `splicesend/youtube.py` and follows no redirects.
- The PC keeps the sign-in in `senders/youtube-signin.bin`, encrypted for your Windows user (DPAPI). Tokens and the client secret never reach the phone, the log or an error message. Searches are not logged. The last six are kept on the phone until you sign out.
- **Use the file in Downloads** makes the PC look there once, at the top level, for a valid `client_secret*.json`. It follows no links, never replaces a file in `senders`, and tells the phone only whether it found one.
- YouTube's script needs a page to run in. It gets one of its own, on port 8447 of the PC's Tailscale address (`Player` in `phone.py`, 127.0.0.1:8769), so the browser keeps it away from the control token, the PC's pictures and the camera.
- YouTube requires the address of the page around its player, so it sees the PC's Tailscale name. Only your own devices can open that address.
- Voice search uses the browser's own speech recognition, which may send what you say to its maker.

## Checked

`tests/test_youtube.py`, `tools/check_youtube.py` and `../tests/check_youtube_links.cjs`: with a stand-in for Google, a stand-in for the player and simulated hands, in Chrome. **Not checked:** an iPhone, the real Google sign-in and API, the real player and its sound, voice search, the Windows encryption, and the second Tailscale address.
