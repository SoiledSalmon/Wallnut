db.getSiblingDB('admin').createUser({
  user: 'wallnut',
  pwd: process.env.APP_KEY,
  roles: ['readWriteAnyDatabase', 'dbAdminAnyDatabase']
});
