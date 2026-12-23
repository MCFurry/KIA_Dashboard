Simple Docker image to create a web-dashboard with Python dash to show some car statistics.
Retrieved data is also regularly send to an InfluxDB.
Tested on a KIA Ev3.


Dockerhub: https://hub.docker.com/r/mcfurry/kia_dashboard

## Settings

Put these in a `.env` file next to `docker-compose.yml` (not in Git), in single quotes, and run `chmod 600 .env`:

```
DASHBOARD_PASSWORD='password for the web page'
KIA_USERNAME='email address of your Kia account'
KIA_PASSWORD='password of your Kia account'
KIA_PIN='PIN of the Kia app'
KIA_VIN='vehicle identification number'
LICENSE_PLATE='shown on the page'
INFLUXDB_TOKEN='token that may read and write the bucket'
```

Create the network once with `docker network create influx-net`, then start with `docker compose up -d --build`.

## Login

The web page can control the car, so it always asks for a password; without `DASHBOARD_PASSWORD` nobody can log in.
A login lasts 180 days from the last visit; changing the password signs everyone out. The volume on `/data` keeps you
logged in after an update.
