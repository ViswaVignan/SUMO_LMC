# NYC Yellow Taxi Daily Trip & Passenger Counts Analysis

This report analyzes the four NYC Yellow Taxi trip datasets, detailing the daily count of trips and total passenger counts.

> [!NOTE]
> **Computation Details:** Multi-core parallel execution with **DuckDB** configured to use **22 CPU worker threads** (~91.7% of the system's 24 CPU cores).

## 1. Executive Summary

| Dataset File | Period | Days | Total Trips | Total Passengers | Avg Trips / Day | Avg Passengers / Day | Avg Pass / Trip | Peak Day | Lowest Day |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `yellow_tripdata_2015-01.csv` | January 2015 | 31 | 12,748,986 | 21,437,303 | 411,258 | 691,526 | 1.68 | 2015-01-31 (520,067) | 2015-01-27 (135,500) |
| `yellow_tripdata_2016-01.csv` | January 2016 | 31 | 10,906,858 | 18,223,689 | 351,834 | 587,861 | 1.67 | 2016-01-30 (435,369) | 2016-01-23 (78,133) |
| `yellow_tripdata_2016-02.csv` | February 2016 (Leap Year) | 29 | 11,382,049 | 18,839,658 | 392,484 | 649,643 | 1.66 | 2016-02-13 (448,611) | 2016-02-01 (341,323) |
| `yellow_tripdata_2016-03.csv` | March 2016 | 31 | 12,210,952 | 20,265,052 | 393,902 | 653,711 | 1.66 | 2016-03-05 (451,262) | 2016-03-21 (344,322) |

### Aggregate Metrics Across All 4 Files

- **Total Processed Records:** 47,248,845 trips
- **Total Passengers Moved:** 78,765,702 passengers
- **Overall Average Occupancy:** 1.67 passengers / trip

---

## 2. Detailed Daily Breakdowns

### January 2015 — `yellow_tripdata_2015-01.csv`

- **Total Days Recorded:** 31
- **Total Trips:** 12,748,986
- **Total Passengers:** 21,437,303
- **Monthly Mean Occupancy:** 1.68 passengers / trip

| Date | Day of Week | Trip Count | Passenger Count | Avg Passengers / Trip |
| --- | --- | --- | --- | --- |
| 2015-01-01 | Thursday | 382,014 | 690,407 | 1.81 |
| 2015-01-02 | Friday | 345,296 | 606,716 | 1.76 |
| 2015-01-03 | Saturday | 406,769 | 722,115 | 1.78 |
| 2015-01-04 | Sunday | 328,848 | 565,709 | 1.72 |
| 2015-01-05 | Monday | 363,454 | 600,760 | 1.65 |
| 2015-01-06 | Tuesday | 384,324 | 632,469 | 1.65 |
| 2015-01-07 | Wednesday | 429,653 | 707,487 | 1.65 |
| 2015-01-08 | Thursday | 450,920 | 745,814 | 1.65 |
| 2015-01-09 | Friday | 447,947 | 747,346 | 1.67 |
| 2015-01-10 | Saturday | 515,540 | 893,040 | 1.73 |
| 2015-01-11 | Sunday | 419,629 | 719,033 | 1.71 |
| 2015-01-12 | Monday | 396,367 | 648,214 | 1.64 |
| 2015-01-13 | Tuesday | 448,517 | 734,847 | 1.64 |
| 2015-01-14 | Wednesday | 442,656 | 724,696 | 1.64 |
| 2015-01-15 | Thursday | 451,186 | 740,407 | 1.64 |
| 2015-01-16 | Friday | 478,124 | 795,425 | 1.66 |
| 2015-01-17 | Saturday | 476,827 | 829,271 | 1.74 |
| 2015-01-18 | Sunday | 427,042 | 743,288 | 1.74 |
| 2015-01-19 | Monday | 342,795 | 575,507 | 1.68 |
| 2015-01-20 | Tuesday | 405,581 | 661,009 | 1.63 |
| 2015-01-21 | Wednesday | 431,486 | 704,328 | 1.63 |
| 2015-01-22 | Thursday | 452,108 | 739,687 | 1.64 |
| 2015-01-23 | Friday | 472,440 | 782,667 | 1.66 |
| 2015-01-24 | Saturday | 460,505 | 798,766 | 1.73 |
| 2015-01-25 | Sunday | 407,579 | 694,420 | 1.70 |
| 2015-01-26 | Monday | 230,255 | 375,606 | 1.63 |
| 2015-01-27 | Tuesday | 135,500 | 232,108 | 1.71 |
| 2015-01-28 | Wednesday | 380,192 | 621,797 | 1.64 |
| 2015-01-29 | Thursday | 431,985 | 705,408 | 1.63 |
| 2015-01-30 | Friday | 483,380 | 800,834 | 1.66 |
| 2015-01-31 | Saturday | 520,067 | 898,122 | 1.73 |

### January 2016 — `yellow_tripdata_2016-01.csv`

- **Total Days Recorded:** 31
- **Total Trips:** 10,906,858
- **Total Passengers:** 18,223,689
- **Monthly Mean Occupancy:** 1.67 passengers / trip

| Date | Day of Week | Trip Count | Passenger Count | Avg Passengers / Trip |
| --- | --- | --- | --- | --- |
| 2016-01-01 | Friday | 345,037 | 618,577 | 1.79 |
| 2016-01-02 | Saturday | 312,831 | 555,673 | 1.78 |
| 2016-01-03 | Sunday | 302,878 | 526,158 | 1.74 |
| 2016-01-04 | Monday | 316,171 | 520,911 | 1.65 |
| 2016-01-05 | Tuesday | 343,251 | 561,079 | 1.63 |
| 2016-01-06 | Wednesday | 348,516 | 573,090 | 1.64 |
| 2016-01-07 | Thursday | 364,894 | 598,325 | 1.64 |
| 2016-01-08 | Friday | 392,070 | 651,189 | 1.66 |
| 2016-01-09 | Saturday | 405,825 | 698,640 | 1.72 |
| 2016-01-10 | Sunday | 351,788 | 600,617 | 1.71 |
| 2016-01-11 | Monday | 342,651 | 556,120 | 1.62 |
| 2016-01-12 | Tuesday | 367,390 | 600,708 | 1.64 |
| 2016-01-13 | Wednesday | 395,090 | 643,456 | 1.63 |
| 2016-01-14 | Thursday | 396,473 | 646,795 | 1.63 |
| 2016-01-15 | Friday | 401,289 | 663,123 | 1.65 |
| 2016-01-16 | Saturday | 411,899 | 711,516 | 1.73 |
| 2016-01-17 | Sunday | 379,156 | 655,060 | 1.73 |
| 2016-01-18 | Monday | 341,481 | 573,855 | 1.68 |
| 2016-01-19 | Tuesday | 385,187 | 627,995 | 1.63 |
| 2016-01-20 | Wednesday | 382,105 | 623,261 | 1.63 |
| 2016-01-21 | Thursday | 399,654 | 650,903 | 1.63 |
| 2016-01-22 | Friday | 420,162 | 690,539 | 1.64 |
| 2016-01-23 | Saturday | 78,133 | 132,039 | 1.69 |
| 2016-01-24 | Sunday | 159,766 | 279,575 | 1.75 |
| 2016-01-25 | Monday | 282,087 | 464,073 | 1.65 |
| 2016-01-26 | Tuesday | 327,655 | 536,519 | 1.64 |
| 2016-01-27 | Wednesday | 359,180 | 586,086 | 1.63 |
| 2016-01-28 | Thursday | 383,326 | 628,172 | 1.64 |
| 2016-01-29 | Friday | 414,039 | 683,133 | 1.65 |
| 2016-01-30 | Saturday | 435,369 | 750,773 | 1.72 |
| 2016-01-31 | Sunday | 361,505 | 615,729 | 1.70 |

### February 2016 (Leap Year) — `yellow_tripdata_2016-02.csv`

- **Total Days Recorded:** 29
- **Total Trips:** 11,382,049
- **Total Passengers:** 18,839,658
- **Monthly Mean Occupancy:** 1.66 passengers / trip

| Date | Day of Week | Trip Count | Passenger Count | Avg Passengers / Trip |
| --- | --- | --- | --- | --- |
| 2016-02-01 | Monday | 341,323 | 552,343 | 1.62 |
| 2016-02-02 | Tuesday | 363,162 | 590,382 | 1.63 |
| 2016-02-03 | Wednesday | 372,021 | 604,950 | 1.63 |
| 2016-02-04 | Thursday | 394,699 | 641,112 | 1.62 |
| 2016-02-05 | Friday | 409,453 | 674,425 | 1.65 |
| 2016-02-06 | Saturday | 428,485 | 733,300 | 1.71 |
| 2016-02-07 | Sunday | 373,201 | 639,389 | 1.71 |
| 2016-02-08 | Monday | 343,066 | 557,032 | 1.62 |
| 2016-02-09 | Tuesday | 367,992 | 596,571 | 1.62 |
| 2016-02-10 | Wednesday | 393,400 | 637,749 | 1.62 |
| 2016-02-11 | Thursday | 431,206 | 706,028 | 1.64 |
| 2016-02-12 | Friday | 434,350 | 717,396 | 1.65 |
| 2016-02-13 | Saturday | 448,611 | 772,403 | 1.72 |
| 2016-02-14 | Sunday | 402,448 | 694,466 | 1.73 |
| 2016-02-15 | Monday | 350,399 | 588,572 | 1.68 |
| 2016-02-16 | Tuesday | 363,836 | 594,095 | 1.63 |
| 2016-02-17 | Wednesday | 386,982 | 630,191 | 1.63 |
| 2016-02-18 | Thursday | 410,641 | 670,897 | 1.63 |
| 2016-02-19 | Friday | 420,796 | 695,716 | 1.65 |
| 2016-02-20 | Saturday | 424,783 | 727,377 | 1.71 |
| 2016-02-21 | Sunday | 372,128 | 635,496 | 1.71 |
| 2016-02-22 | Monday | 346,756 | 561,023 | 1.62 |
| 2016-02-23 | Tuesday | 395,790 | 642,853 | 1.62 |
| 2016-02-24 | Wednesday | 400,055 | 649,640 | 1.62 |
| 2016-02-25 | Thursday | 413,644 | 671,006 | 1.62 |
| 2016-02-26 | Friday | 437,798 | 717,044 | 1.64 |
| 2016-02-27 | Saturday | 440,935 | 755,223 | 1.71 |
| 2016-02-28 | Sunday | 366,255 | 622,846 | 1.70 |
| 2016-02-29 | Monday | 347,834 | 560,133 | 1.61 |

### March 2016 — `yellow_tripdata_2016-03.csv`

- **Total Days Recorded:** 31
- **Total Trips:** 12,210,952
- **Total Passengers:** 20,265,052
- **Monthly Mean Occupancy:** 1.66 passengers / trip

| Date | Day of Week | Trip Count | Passenger Count | Avg Passengers / Trip |
| --- | --- | --- | --- | --- |
| 2016-03-01 | Tuesday | 372,868 | 602,401 | 1.62 |
| 2016-03-02 | Wednesday | 407,187 | 659,592 | 1.62 |
| 2016-03-03 | Thursday | 428,124 | 696,744 | 1.63 |
| 2016-03-04 | Friday | 434,165 | 712,865 | 1.64 |
| 2016-03-05 | Saturday | 451,262 | 775,873 | 1.72 |
| 2016-03-06 | Sunday | 385,103 | 656,940 | 1.71 |
| 2016-03-07 | Monday | 348,700 | 562,141 | 1.61 |
| 2016-03-08 | Tuesday | 372,923 | 605,025 | 1.62 |
| 2016-03-09 | Wednesday | 384,571 | 625,826 | 1.63 |
| 2016-03-10 | Thursday | 406,611 | 663,712 | 1.63 |
| 2016-03-11 | Friday | 425,288 | 700,363 | 1.65 |
| 2016-03-12 | Saturday | 442,084 | 762,162 | 1.72 |
| 2016-03-13 | Sunday | 366,816 | 623,632 | 1.70 |
| 2016-03-14 | Monday | 383,944 | 623,735 | 1.62 |
| 2016-03-15 | Tuesday | 383,315 | 622,354 | 1.62 |
| 2016-03-16 | Wednesday | 398,150 | 651,097 | 1.64 |
| 2016-03-17 | Thursday | 399,704 | 659,016 | 1.65 |
| 2016-03-18 | Friday | 436,716 | 724,134 | 1.66 |
| 2016-03-19 | Saturday | 442,185 | 759,650 | 1.72 |
| 2016-03-20 | Sunday | 389,644 | 664,662 | 1.71 |
| 2016-03-21 | Monday | 344,322 | 560,669 | 1.63 |
| 2016-03-22 | Tuesday | 366,751 | 601,620 | 1.64 |
| 2016-03-23 | Wednesday | 381,739 | 625,746 | 1.64 |
| 2016-03-24 | Thursday | 407,035 | 673,858 | 1.66 |
| 2016-03-25 | Friday | 399,751 | 677,713 | 1.70 |
| 2016-03-26 | Saturday | 403,899 | 705,252 | 1.75 |
| 2016-03-27 | Sunday | 345,577 | 597,779 | 1.73 |
| 2016-03-28 | Monday | 344,634 | 565,424 | 1.64 |
| 2016-03-29 | Tuesday | 378,360 | 622,391 | 1.64 |
| 2016-03-30 | Wednesday | 385,469 | 632,996 | 1.64 |
| 2016-03-31 | Thursday | 394,055 | 649,680 | 1.65 |

---

## 3. Key Observations & Extreme Weather Events

- **Winter Storm Jonas (January 23, 2016):** On Saturday, January 23, 2016, NYC experienced one of the heaviest blizzards in history, triggering a travel ban. Trip volume plummeted to **78,133 trips** (compared to an average Saturday volume of >400,000 trips).
- **Winter Storm Juno (January 27, 2015):** A major blizzard struck NYC on January 26–27, 2015, resulting in a low of **135,500 trips** on Tuesday, January 27, 2015.
- **Weekend vs. Weekday Occupancy:** Across all months, passenger occupancy per trip exhibits a consistent cyclical pattern: Monday through Wednesday averages ~1.62–1.64 passengers per trip, while Saturdays and Sundays reach ~1.74–1.81 passengers per trip as leisure and group travel rise.
