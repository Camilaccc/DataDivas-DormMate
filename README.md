# DormMate

DormMate is Ocean Bay University’s campus housing and roommate-matching capstone. This package connects the home page, housing page, signup and login previews, roommate questionnaire, confirmation page, and dashboard.

## Run it in your browser

1. Extract the ZIP and open the `DormMate` folder in PyCharm.
2. Run `server.py` with Python 3.10 or newer. In the PyCharm terminal, you can also run `python server.py` (or `py server.py` on Windows). The preview uses Python’s standard library and needs no packages or database credentials.
3. Keep the server running and open **http://127.0.0.1:8000** in Chrome or Edge. If you edit a file, save it and refresh the browser. Restart the server after editing Python files.
4. Choose **Get started**, enter fictional details, and continue through the roommate questionnaire. On the confirmation page, click **Open dashboard preview**. The **Dashboard** navigation link also opens it directly.

Use fictional information throughout. Signup, login, and questionnaire submission preview the page flow. They discard what you enter and use the dashboard’s separate demo account chooser. Dashboard settings, interests, and messages save to the local SQLite file `demo.sqlite3`, which is created on first run. To reset the demo, stop the server and rename that generated file before restarting. Keep it out of the team repository.

### Try matching and messaging

1. In the dashboard, choose **Jamie Rivera**. On Maya Chen’s card, select **Express interest**.
2. Open the same address in an InPrivate or Incognito window, go to **Dashboard**, and choose **Maya Chen**. Express interest in Jamie.
3. In Jamie’s window, click **Refresh matches**. Open the chat from **My matches** in both windows. Send a test message from either window. The other window checks for messages about every 1.5 seconds.
4. Under **Account settings**, change a demo preference, save, then refresh the page to confirm it persisted.

## Files

| File | Role |
| --- | --- |
| `index.html`, `housing.html` | Home and housing information |
| `sign-up.html`, `edit-profile.html`, `account-created.html` | Account form, questionnaire, and completion screen |
| `dashboard.html`, `dashboard.js` | Dashboard and same-origin API calls |
| `style.css`, `styles.css` | Shared site styling and dashboard/confirmation components |
| `server.py` | Local page server, SQLite demo, and reference routes |
| `matching.py` | Local classifier and compatibility explanations |

`sign-up.html` is the canonical signup page, and `account-created.html` is the canonical confirmation page. The demo server redirects links to the older filenames.

## SQL handoff for the project partner

Start from your team’s existing backend and student table. Keep the SQLite demo as a separate local reference. The team’s SQL schema and login code were unavailable for this handoff, so first compare the fields below with your actual columns and identify the primary key you use for a student. Run any schema changes on a development database first.

### Connect signup, login, and the questionnaire

1. In `sign-up.html`, replace the preview submit handlers for `signup-form` and `login-form` with calls to your backend’s registration and login routes. The signup form currently collects a username and password. If your system logs in by school email, collect the school email during signup or change both forms to use your existing identifier consistently. Use your backend’s password hashing and session support. After signup succeeds, open the questionnaire. After login succeeds, open the dashboard or send the student to the questionnaire if their profile is incomplete.
2. In `edit-profile.html`, replace the `profile-form` redirect with a submission to your profile route. Validate fields on the server and insert or update the questionnaire using the student ID from the signed-in session. Treat any student ID typed in a form as profile data only. On success, show `account-created.html` with a saved-profile confirmation and a dashboard link. When there’s an error, keep the answers on screen and show the student what to fix.
3. Serve the dashboard and API from the same origin. Remove the demo banner and account picker from `dashboard.html`, remove the picker handler and demo call from `dashboard.js`, and leave out `/api/demo` on the deployed backend. Have every dashboard route identify the student from the authenticated session. Apply the app’s CSRF protection to writes and keep SQL credentials in server-side environment configuration.

### Connect the dashboard routes

| Route | What the SQL backend should do |
| --- | --- |
| `GET /api/dashboard` | Read the current profile and eligible, completed roommate profiles. Return `{profile, cards}`. Both use `id`, `name`, `budget`, `sleep`, and `cleanliness`. Each card also needs `sent`, `matched`, `label`, and `detail`. Exclude the current student and expose only the profile fields shown on the cards. |
| `POST /api/settings` | Validate `{name, budget, sleep, cleanliness}`, update the signed-in student’s rows, and return `{}` on success. Keep these fields consistent with the questionnaire. |
| `POST /api/interest/<student_id>` | Validate the recipient’s eligibility and save interest under a unique sender/recipient pair. Check for the reverse pair and return `{matched: true}` or `{matched: false}`. |
| `GET /api/messages/<student_id>` | Require mutual interest and return this pair’s messages in chronological order as objects with `id`, `sender`, `body`, and `sent_at`. |
| `POST /api/messages/<student_id>` | Require mutual interest again, accept `{body}`, and insert the message using the signed-in student as sender. Return JSON such as `{}` after saving. |

Use parameterized queries and return JSON errors such as `{"error":"Please sign in."}` with the appropriate HTTP status. The dashboard expects JSON responses. Use stable IDs consistently across profiles, cards, and message senders, including their JSON type. If the team lacks interests or messages tables, add them with sender and recipient foreign keys to the student table. Give messages a primary key and timestamp, and enforce a unique sender/recipient pair on interests so repeat clicks do not duplicate requests. The SQL statements inside `server.py` illustrate the demo’s behavior. Adapt SQLite-specific syntax and placeholder conventions to your existing database driver.

### Map the questionnaire

| Form field | Backend or classifier mapping |
| --- | --- |
| `name`, `student_id`, `email`, `age`, `gender`, `major` | Profile fields. Use the display name on cards. Keep student identifiers and school email private. Store other fields according to your team’s profile requirements. |
| `budget` | Monthly dollar limit as an integer. |
| `schedule` | Map to `sleep` and normalize Early Bird to `Early riser`, Night Owl to `Night owl`, and Flexible to `Flexible`. Use the same values in settings. |
| `cleanliness` | Integer from 1 to 5. |
| `room_type`, `move_in` | Room preference and an ISO date in YYYY-MM-DD format. |
| `smoker`, `pets`, `car` | Use booleans. An omitted checkbox is false. Only smoker and pets go into the classifier. |
| `interests` | Comma-separated hobbies. |

Call `assess(current_student, candidate)` with mapped questionnaire values to generate `label` and `detail`. The local model compares budget, sleep schedule, and cleanliness using fictional training pairs. Optional answers refine the explanation. It needs no API key. Leave profiles with missing required answers out of matching until they are complete. Mutual interest controls messaging independently of the compatibility label.

### Verify the SQL integration

- Register two test accounts, save distinct questionnaire answers, and sign in again. Confirm each student sees their saved profile after refreshing.
- Send interest from one account and verify chat is blocked. Send interest back, refresh matches, and verify that both can open the conversation.
- Send a message, restart the app, and verify the message and interest remain in the real database.
- Check that signed-out requests and requests from an unrelated account cannot read or send messages for the matched pair.
