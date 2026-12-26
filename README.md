# Vidiots calendar

An unofficial iCal feed of upcoming screenings at [Vidiots](https://vidiotsfoundation.org/) in Los Angeles. It updates once a day.

## Subscribe

Replace `USERNAME` with the GitHub account that owns this repository:

    https://USERNAME.github.io/vidiots-calendar/vidiots.ics

- **Apple Calendar:** File > New Calendar Subscription, then paste the link.
- **Google Calendar (on the web):** Other calendars > + > From URL, then paste the link.

Subscribe to the link rather than importing the file. An imported file never updates.

## Set up

1. Put these files in a public repository named `vidiots-calendar`.
2. Under Settings > Pages, set Source to **GitHub Actions**.
3. Under Actions > Update calendar, choose **Run workflow**.

## How it works

`build_calendar.py` reads the theater's public listings and writes `vidiots.ics`. It uses only the Python standard library.

- Each showtime keeps the same ID, so a changed time updates the event.
- Cancelled screenings disappear. Past ones stay for 60 days.
- If the listings come back empty, or drop by more than half, the run fails and the last good calendar stays up. If the drop is real, run the workflow by hand with **force** checked.
