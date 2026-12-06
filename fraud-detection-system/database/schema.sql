-- Real-Time Financial Fraud Detection System - MySQL 8.0+ Relational Schema
-- Tables: Users, Accounts, Transactions, Fraud_Flags

CREATE DATABASE IF NOT EXISTS fraud_detection
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE fraud_detection;

CREATE TABLE IF NOT EXISTS Users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(160) NOT NULL UNIQUE,
    phone VARCHAR(32) NULL,
    home_city VARCHAR(80) NOT NULL,
    home_country CHAR(2) NOT NULL,
    home_lat DECIMAL(9, 6) NOT NULL,
    home_lon DECIMAL(9, 6) NOT NULL,
    kyc_tier ENUM('STANDARD', 'ENHANCED', 'VIP') NOT NULL DEFAULT 'STANDARD',
    risk_segment ENUM('LOW', 'MEDIUM', 'HIGH') NOT NULL DEFAULT 'LOW',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_users_country (home_country),
    INDEX idx_users_risk (risk_segment)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS Accounts (
    account_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    account_number VARCHAR(32) NOT NULL UNIQUE,
    account_type ENUM('CHECKING', 'SAVINGS', 'CREDIT', 'BUSINESS') NOT NULL,
    currency CHAR(3) NOT NULL DEFAULT 'USD',
    balance DECIMAL(14, 2) NOT NULL DEFAULT 0.00,
    daily_limit DECIMAL(14, 2) NOT NULL DEFAULT 10000.00,
    status ENUM('ACTIVE', 'FROZEN', 'CLOSED') NOT NULL DEFAULT 'ACTIVE',
    opened_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_accounts_user
        FOREIGN KEY (user_id) REFERENCES Users(user_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    INDEX idx_accounts_user_status (user_id, status)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS Transactions (
    transaction_id INT AUTO_INCREMENT PRIMARY KEY,
    transaction_ref VARCHAR(64) NOT NULL UNIQUE,
    account_id INT NOT NULL,
    merchant_name VARCHAR(140) NOT NULL,
    merchant_category VARCHAR(64) NOT NULL,
    amount DECIMAL(14, 2) NOT NULL,
    currency CHAR(3) NOT NULL DEFAULT 'USD',
    channel ENUM('CARD_PRESENT', 'ONLINE', 'WIRE', 'ACH', 'MOBILE_APP', 'ATM') NOT NULL,
    location_city VARCHAR(80) NOT NULL,
    location_country CHAR(2) NOT NULL,
    location_lat DECIMAL(9, 6) NOT NULL,
    location_lon DECIMAL(9, 6) NOT NULL,
    device_fingerprint VARCHAR(64) NOT NULL,
    ip_address VARCHAR(45) NOT NULL,
    status ENUM('APPROVED', 'FLAGGED', 'BLOCKED') NOT NULL DEFAULT 'APPROVED',
    is_fraud TINYINT(1) NOT NULL DEFAULT 0,
    fraud_probability DECIMAL(6, 4) NOT NULL DEFAULT 0.0000,
    inference_ms DECIMAL(8, 3) NOT NULL DEFAULT 0.000,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_transactions_account
        FOREIGN KEY (account_id) REFERENCES Accounts(account_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    INDEX idx_tx_account_created (account_id, created_at DESC),
    INDEX idx_tx_status_created (status, created_at DESC),
    INDEX idx_tx_created (created_at DESC)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS Fraud_Flags (
    flag_id INT AUTO_INCREMENT PRIMARY KEY,
    transaction_id INT NOT NULL UNIQUE,
    user_id INT NOT NULL,
    risk_score DECIMAL(6, 4) NOT NULL,
    decision ENUM('FLAGGED', 'BLOCKED') NOT NULL,
    trigger_reasons JSON NOT NULL,
    model_version VARCHAR(40) NOT NULL,
    review_status ENUM('OPEN', 'CONFIRMED_FRAUD', 'FALSE_POSITIVE') NOT NULL DEFAULT 'OPEN',
    reviewer_notes VARCHAR(500) NULL,
    reviewed_at TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_flags_transaction
        FOREIGN KEY (transaction_id) REFERENCES Transactions(transaction_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_flags_user
        FOREIGN KEY (user_id) REFERENCES Users(user_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    INDEX idx_flags_review_created (review_status, created_at DESC),
    INDEX idx_flags_user (user_id, created_at DESC)
) ENGINE=InnoDB;
