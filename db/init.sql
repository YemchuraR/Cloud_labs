-- Скорочена схема online_banking для лабораторної роботи 1
-- Таблиці: bank_details, customers, accounts, transactions
-- Сумісно з MySQL 8.0 (Docker mysql:8.0 і Cloud SQL / RDS / Azure MySQL)

CREATE DATABASE IF NOT EXISTS online_banking
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE online_banking;

CREATE TABLE IF NOT EXISTS bank_details (
  bank_detail_id INT NOT NULL AUTO_INCREMENT,
  bank_name VARCHAR(255) NOT NULL,
  bank_code VARCHAR(50) NOT NULL,
  iban VARCHAR(34) NOT NULL,
  swift VARCHAR(11) NOT NULL,
  PRIMARY KEY (bank_detail_id),
  UNIQUE KEY iban (iban)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS customers (
  customer_id INT NOT NULL AUTO_INCREMENT,
  first_name VARCHAR(100) NOT NULL,
  last_name VARCHAR(100) NOT NULL,
  date_of_birth DATE NOT NULL,
  email VARCHAR(255) NOT NULL,
  phone VARCHAR(20) DEFAULT NULL,
  created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (customer_id),
  UNIQUE KEY email (email),
  UNIQUE KEY phone (phone),
  KEY idx_customers_last_name (last_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS accounts (
  account_id INT NOT NULL AUTO_INCREMENT,
  customer_id INT NOT NULL,
  bank_detail_id INT NOT NULL,
  account_number VARCHAR(20) NOT NULL,
  account_type ENUM('savings','checking','current') NOT NULL,
  balance DECIMAL(18,2) DEFAULT 0.00,
  created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (account_id),
  UNIQUE KEY account_number (account_number),
  KEY customer_id (customer_id),
  KEY bank_detail_id (bank_detail_id),
  CONSTRAINT accounts_ibfk_1 FOREIGN KEY (customer_id) REFERENCES customers (customer_id),
  CONSTRAINT accounts_ibfk_2 FOREIGN KEY (bank_detail_id) REFERENCES bank_details (bank_detail_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS transactions (
  transaction_id INT NOT NULL AUTO_INCREMENT,
  from_account_id INT NOT NULL,
  to_account_id INT NOT NULL,
  amount DECIMAL(18,2) NOT NULL,
  currency CHAR(3) NOT NULL,
  transaction_date TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  comment VARCHAR(255) DEFAULT NULL,
  PRIMARY KEY (transaction_id),
  KEY from_account_id (from_account_id),
  KEY to_account_id (to_account_id),
  CONSTRAINT transactions_ibfk_1 FOREIGN KEY (from_account_id) REFERENCES accounts (account_id),
  CONSTRAINT transactions_ibfk_2 FOREIGN KEY (to_account_id) REFERENCES accounts (account_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Початкові дані (лише якщо таблиці порожні, щоб повторний запуск не дублював)
INSERT INTO bank_details (bank_detail_id, bank_name, bank_code, iban, swift)
SELECT * FROM (
  SELECT 1 AS bank_detail_id,'PrivatBank' AS bank_name,'PB001' AS bank_code,'UA12345678901234567890123456789012' AS iban,'PBANKUA' AS swift UNION ALL
  SELECT 2,'OschadBank','OB002','UA22345678901234567890123456789012','OSCHUA' UNION ALL
  SELECT 3,'Raiffeisen','RB003','UA32345678901234567890123456789012','RAIFUA' UNION ALL
  SELECT 4,'AlfaBank','AB004','UA42345678901234567890123456789012','ALFAUA' UNION ALL
  SELECT 5,'UkrsibBank','UB005','UA52345678901234567890123456789012','UKRSUA'
) t WHERE NOT EXISTS (SELECT 1 FROM bank_details);

INSERT INTO customers (customer_id, first_name, last_name, date_of_birth, email, phone)
SELECT * FROM (
  SELECT 1 AS customer_id,'Ivan' AS first_name,'Petrenko' AS last_name,CAST('1990-01-10' AS DATE) AS date_of_birth,'ivan.petrenko@example.com' AS email,'0501111111' AS phone UNION ALL
  SELECT 2,'Olena','Shevchenko','1985-03-25','olena.shevchenko@example.com','0502222222' UNION ALL
  SELECT 3,'Taras','Kovalenko','1992-07-14','taras.kovalenko@example.com','0503333333' UNION ALL
  SELECT 4,'Svitlana','Bondar','1988-12-05','svitlana.bondar@example.com','0504444444' UNION ALL
  SELECT 5,'Andriy','Melnyk','1995-06-30','andriy.melnyk@example.com','0505555555'
) t WHERE NOT EXISTS (SELECT 1 FROM customers);

INSERT INTO accounts (account_id, customer_id, bank_detail_id, account_number, account_type, balance)
SELECT * FROM (
  SELECT 1 AS account_id,1 AS customer_id,1 AS bank_detail_id,'ACC1001' AS account_number,'savings' AS account_type,1000.00 AS balance UNION ALL
  SELECT 2,2,2,'ACC1002','checking',1500.00 UNION ALL
  SELECT 3,3,3,'ACC1003','current',2000.00 UNION ALL
  SELECT 4,4,4,'ACC1004','savings',2500.00 UNION ALL
  SELECT 5,5,5,'ACC1005','checking',3000.00
) t WHERE NOT EXISTS (SELECT 1 FROM accounts);

INSERT INTO transactions (transaction_id, from_account_id, to_account_id, amount, currency, comment)
SELECT * FROM (
  SELECT 1 AS transaction_id,1 AS from_account_id,2 AS to_account_id,100.00 AS amount,'USD' AS currency,'Payment' AS comment UNION ALL
  SELECT 2,2,3,200.00,'EUR','Invoice' UNION ALL
  SELECT 3,3,4,150.00,'USD','Transfer' UNION ALL
  SELECT 4,4,5,250.00,'USD','Payment' UNION ALL
  SELECT 5,5,1,300.00,'EUR','Invoice'
) t WHERE NOT EXISTS (SELECT 1 FROM transactions);
