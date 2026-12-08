# texas-residential-electric-plan-analyzer

## Demo Video
[![Texas Electric Plan Analyzer Demo](https://img.youtube.com/vi/HRZP7f1a0Uo/hqdefault.jpg)](https://youtu.be/HRZP7f1a0Uo)
## Overview

**texas-residential-electric-plan-analyzer** is a tool built to help residential shoppers in Texas choose the best electricity plan for them.

Today, residential shoppers in Texas (ERCOT) have many electricity plans to choose from. There are 40+ retail electricity providers (REPs) serving the ERCOT market alone, and each provider may offer many plans with their own billing structures, incentives, and fees.

Most shoppers are short on time, so comparing plans well is nearly impossible, and many end up overpaying for electricity.

**texas-residential-electric-plan-analyzer** solves this by accepting the shopper's Smart Meter Texas monthly usage export as input. It then shows each plan's projected cost based on the shopper's actual usage.

## How to Get Your Smart Meter Texas Monthly Usage Export

1. Create an account on [smartmetertexas.com](http://smartmetertexas.com).
2. Sign in and go to <https://www.smartmetertexas.com/dashboard/>.
3. Set **Report Type** to **"Monthly Billing Information"**.
4. Set the start and end dates to cover the past 12 months.
   - Example start date: Dec 2025
   - Example end date: Dec 2026
5. Click **"Submit Update"**.
6. Click **"Export My Report"** to generate a file called `MonthlyData.csv`.
<img width="2048" height="1278" alt="Untitled Design (1)" src="https://github.com/user-attachments/assets/e03ea564-2ab4-4ae9-b58b-164b8a18220f" />

## MVP Scope

To ship a working product quickly, some features were left out of the first version. They are planned for future releases.

### Utilities

The tool currently supports only plans that serve the **Oncor** utility. Support for other ERCOT utilities is coming soon:

- AEP Texas Central
- AEP Texas North
- CenterPoint Energy Houston Electric LLC
- Lubbock Power & Light System
- Texas-New Mexico Power Company
- Nueces Electric Cooperative

### Plan Types

The tool currently supports only plans that are:

- Fixed-rate (not variable)
- Not time-of-use based
- Not prepaid

### Usage Data

The tool currently requires a Smart Meter Texas Monthly Data Export covering **12 months**.

Future plans:

- Support exports covering shorter periods, or no export at all (estimate usage from the entered address, or use a default).
- Support other Smart Meter Texas export types to enable time-of-use plan analysis:
  - Energy Data 15 Min Interval
  - Daily Meter Reads

### Markets

The tool currently supports only the Texas market. Since this would be useful in other deregulated markets, we plan to explore supporting them in the future.

## Architecture
<img width="3324" height="1904" alt="image" src="https://github.com/user-attachments/assets/bde606f0-8ff1-4e4a-add6-ee952e0402e1" />



