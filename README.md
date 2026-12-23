Simple Docker image to create a web-dashboard with Python dash to show some car statistics.
Retrieved data is also regularly send to an InfluxDB.
Tested on a KIA Ev3.


Dockerhub: https://hub.docker.com/r/mcfurry/kia_dashboard

## Login

The web page can control the car, so it always asks for a password. Set it in a `.env` file next to `docker-compose.yml`
(not in Git), in single quotes, and pass it on as `DASHBOARD_PASSWORD`:

```
DASHBOARD_PASSWORD='your password'
```

Mount a volume on `/data` to stay logged in after an update. A login lasts 180 days from the last visit; changing the
password signs everyone out. Without a password nobody can log in.
