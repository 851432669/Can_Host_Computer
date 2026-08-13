-- Run as a MySQL administrator after changing the password below.
CREATE DATABASE IF NOT EXISTS can_upgrade
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE USER IF NOT EXISTS 'can_user'@'127.0.0.1'
  IDENTIFIED BY 'change_me';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES
  ON can_upgrade.* TO 'can_user'@'127.0.0.1';
FLUSH PRIVILEGES;

