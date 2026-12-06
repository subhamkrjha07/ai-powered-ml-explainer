-- Seed data for Real-Time Financial Fraud Detection System (MySQL 8.0+)
USE fraud_detection;

INSERT INTO Users (user_id, full_name, email, phone, home_city, home_country, home_lat, home_lon, kyc_tier, risk_segment) VALUES
(1, 'Elena Vance', 'elena.vance@horizonbank.io', '+1-212-555-0141', 'New York', 'US', 40.712776, -74.005974, 'VIP', 'LOW'),
(2, 'Marcus Thorne', 'marcus.thorne@horizonbank.io', '+1-415-555-0192', 'San Francisco', 'US', 37.774929, -122.419416, 'ENHANCED', 'LOW'),
(3, 'Priya Nair', 'priya.nair@horizonbank.io', '+44-20-7946-0911', 'London', 'GB', 51.507351, -0.127758, 'ENHANCED', 'MEDIUM'),
(4, 'Lucas Meyer', 'lucas.meyer@horizonbank.io', '+49-30-5550-2211', 'Berlin', 'DE', 52.520008, 13.404954, 'STANDARD', 'LOW'),
(5, 'Sophia Chen', 'sophia.chen@horizonbank.io', '+65-6789-4321', 'Singapore', 'SG', 1.352083, 103.819836, 'VIP', 'LOW'),
(6, 'Devon Brooks', 'devon.brooks@horizonbank.io', '+1-312-555-0174', 'Chicago', 'US', 41.878113, -87.629799, 'STANDARD', 'HIGH'),
(7, 'Amara Okafor', 'amara.okafor@horizonbank.io', '+1-512-555-0166', 'Austin', 'US', 30.267153, -97.743057, 'ENHANCED', 'MEDIUM'),
(8, 'Kenji Takahashi', 'kenji.takahashi@horizonbank.io', '+81-3-5550-0199', 'Tokyo', 'JP', 35.676192, 139.650311, 'VIP', 'LOW')
ON DUPLICATE KEY UPDATE full_name = VALUES(full_name);

INSERT INTO Accounts (account_id, user_id, account_number, account_type, currency, balance, daily_limit, status) VALUES
(101, 1, 'US-CHK-884102', 'CHECKING', 'USD', 84520.50, 25000.00, 'ACTIVE'),
(102, 2, 'US-CRD-449201', 'CREDIT', 'USD', 19400.00, 15000.00, 'ACTIVE'),
(103, 3, 'GB-BUS-773019', 'BUSINESS', 'USD', 142800.00, 50000.00, 'ACTIVE'),
(104, 4, 'DE-CHK-331904', 'CHECKING', 'USD', 23150.75, 10000.00, 'ACTIVE'),
(105, 5, 'SG-SAV-991205', 'SAVINGS', 'USD', 310400.00, 40000.00, 'ACTIVE'),
(106, 6, 'US-CHK-662018', 'CHECKING', 'USD', 6240.00, 5000.00, 'ACTIVE'),
(107, 7, 'US-CRD-550192', 'CREDIT', 'USD', 11850.00, 12000.00, 'ACTIVE'),
(108, 8, 'JP-BUS-220481', 'BUSINESS', 'USD', 195000.00, 60000.00, 'ACTIVE')
ON DUPLICATE KEY UPDATE balance = VALUES(balance);
