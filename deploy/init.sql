\getenv app_key APP_KEY
CREATE ROLE wallnut LOGIN PASSWORD :'app_key';
GRANT CONNECT, CREATE ON DATABASE wallnut TO wallnut;
