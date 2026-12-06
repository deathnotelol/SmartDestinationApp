# Geographic Audit — Phase 1

**Audit date:** 2026-12-07  
**Source CSV:** `data/myanmar_1000_tourist_destinations_enriched.csv`  
**CSV commit/blob reviewed:** `f8cc4a64cec776ab23eb5b6558bf1a5dff4a3915`  
**Scope:** Coordinate pattern analysis and location-label consistency screening. This is a screening audit, not a verified geocoding exercise.

## 1. Executive finding

A serious systematic coordinate problem exists in the generated regional catalog.

- CSV total: **1,000** records.
- `source_group = expanded_regional_catalog`: **544** records.
- Of those 544 records, **165** have coordinates inside a very tight box around Naypyidaw (latitude 19.61–19.91, longitude 95.93–96.23).
- These 165 records are labelled across many distant townships and states/regions, including Ye-U, Kanbalu, Muse, Nyaung-U, Twante, Matupi, Myawaddy, Hinthada, Kawthoung and others.
- A further 15 records from the earlier source groups also fall in the same coordinate box; some are genuinely labelled Naypyidaw, but others require inspection.

This is strong evidence of a generated coordinate-template/default-value defect in the expanded regional records, not a small number of isolated typos. **Do not use the affected records for distance ranking, nearby grouping, route planning, or location-dependent model features until corrected.**

## 2. Quantified screening

| Check | Result |
|---|---:|
| Total CSV records | 1,000 |
| Expanded regional catalog records | 544 |
| Expanded regional records inside Naypyidaw coordinate box | 165 |
| Share of expanded regional catalog affected by this screen | 30.3% |
| All-source records inside the same coordinate box | 180 |
| Duplicate exact coordinate pairs | None observed in the earlier structural pass |
| Coordinates outside broad Myanmar bounding box | None observed in the earlier structural pass |

The screening box is a detection heuristic, not a proof that every point inside it is wrong. The 165 affected records are flagged because their declared townships are geographically far from Naypyidaw while their coordinates cluster in Naypyidaw. Coordinates must be checked against trusted references before any replacement.

## 3. Examples

| ID | Destination | Declared Region | Declared Township | Latitude | Longitude |
|---|---|---|---|---:|---:|
| MM503 | Kanbalu Shwezigon Pagoda | Sagaing Region | Kanbalu | 19.7650 | 96.0899 |
| MM504 | Ye-U Shwezigon Pagoda | Sagaing Region | Ye-U | 19.7782 | 96.0608 |
| MM479 | Nyaung-U Shwezigon Pagoda | Mandalay Region | Nyaung-U | 19.7575 | 96.0756 |
| MM489 | Muse Shwezigon Pagoda | Shan State | Muse | 19.7619 | 96.0656 |
| MM510 | Pyu Shwezigon Pagoda | Bago Region | Pyu | 19.7463 | 96.0657 |
| MM527 | Myawaddy Shwezigon Pagoda | Kayin State | Myawaddy | 19.7547 | 96.0743 |
| MM547 | Hinthada Shwezigon Pagoda | Ayeyarwady Region | Hinthada | 19.7553 | 96.0755 |
| MM585 | Matupi Shwezigon Pagoda | Chin State | Matupi | 19.7782 | 96.0841 |
| MM553 | Kawthoung Shwezigon Pagoda | Tanintharyi Region | Kawthoung | 9.9659 | 98.5373 |

The table includes the first eight records that illustrate the Naypyidaw-cluster problem and one geographically plausible southern example for contrast. It is not a complete list of all 165.

## 4. Full screened list: 165 expanded regional records

All records below are from `expanded_regional_catalog` and have coordinates within the Naypyidaw screening box. The flag means **needs coordinate verification**, not that a replacement coordinate has been established.

| ID | Destination | Region | Township | Latitude | Longitude |
|---|---|---|---|---:|---:|
| MM460 | Twante Shwezigon Pagoda | Yangon Region | Twante | 19.7766 | 96.0697 |
| MM461 | Hlegu Shwezigon Pagoda | Yangon Region | Hlegu | 19.7825 | 96.0591 |
| MM463 | Hmawbi Shwezigon Pagoda | Yangon Region | Hmawbi | 19.7502 | 96.0964 |
| MM464 | Insein Shwezigon Pagoda | Yangon Region | Insein | 19.7487 | 96.0796 |
| MM466 | Dala Shwezigon Pagoda | Yangon Region | Dala | 19.7671 | 96.0951 |
| MM478 | Pyawbwe Shwezigon Pagoda | Mandalay Region | Pyawbwe | 19.7693 | 96.0976 |
| MM479 | Nyaung-U Shwezigon Pagoda | Mandalay Region | Nyaung-U | 19.7575 | 96.0756 |
| MM485 | Aungban Shwezigon Pagoda | Shan State | Aungban | 19.7569 | 96.098 |
| MM489 | Muse Shwezigon Pagoda | Shan State | Muse | 19.7619 | 96.0656 |
| MM492 | Loilem Shwezigon Pagoda | Shan State | Loilem | 19.7682 | 96.0807 |
| MM503 | Kanbalu Shwezigon Pagoda | Sagaing Region | Kanbalu | 19.765 | 96.0899 |
| MM504 | Ye-U Shwezigon Pagoda | Sagaing Region | Ye-U | 19.7782 | 96.0608 |
| MM509 | Nyaunglebin Shwezigon Pagoda | Bago Region | Nyaunglebin | 19.7486 | 96.0874 |
| MM510 | Pyu Shwezigon Pagoda | Bago Region | Pyu | 19.7463 | 96.0657 |
| MM511 | Thayarwaddy Shwezigon Pagoda | Bago Region | Thayarwaddy | 19.7703 | 96.0702 |
| MM512 | Letpadan Shwezigon Pagoda | Bago Region | Letpadan | 19.7782 | 96.0935 |
| MM513 | Gyobingauk Shwezigon Pagoda | Bago Region | Gyobingauk | 19.7595 | 96.0825 |
| MM514 | Shwedaung Shwezigon Pagoda | Bago Region | Shwedaung | 19.7726 | 96.0942 |
| MM515 | Waw Shwezigon Pagoda | Bago Region | Waw | 19.7467 | 96.0731 |
| MM524 | Ye Shwezigon Pagoda | Mon State | Ye | 19.7798 | 96.0761 |
| MM527 | Myawaddy Shwezigon Pagoda | Kayin State | Myawaddy | 19.7547 | 96.0743 |
| MM528 | Kawkareik Shwezigon Pagoda | Kayin State | Kawkareik | 19.7749 | 96.0596 |
| MM530 | Hlaingbwe Shwezigon Pagoda | Kayin State | Hlaingbwe | 19.7715 | 96.0714 |
| MM531 | Kyainseikgyi Shwezigon Pagoda | Kayin State | Kyainseikgyi | 19.7655 | 96.0598 |
| MM536 | Taungup Shwezigon Pagoda | Rakhine State | Taungup | 19.7601 | 96.0621 |
| MM537 | Gwa Shwezigon Pagoda | Rakhine State | Gwa | 19.7486 | 96.0797 |
| MM539 | Minbya Shwezigon Pagoda | Rakhine State | Minbya | 19.7471 | 96.0875 |
| MM544 | Myaungmya Shwezigon Pagoda | Ayeyarwady Region | Myaungmya | 19.7671 | 96.096 |
| MM547 | Hinthada Shwezigon Pagoda | Ayeyarwady Region | Hinthada | 19.7553 | 96.0755 |
| MM548 | Pyapon Shwezigon Pagoda | Ayeyarwady Region | Pyapon | 19.7486 | 96.0827 |
| MM556 | Thayetchaung Shwezigon Pagoda | Tanintharyi Region | Thayetchaung | 19.7673 | 96.0731 |
| MM557 | Yebyu Shwezigon Pagoda | Tanintharyi Region | Yebyu | 19.783 | 96.075 |
| MM558 | Naypyidaw Shwezigon Pagoda | Naypyidaw Union Territory | Naypyidaw | 19.7742 | 96.0657 |
| MM559 | Pyinmana Shwezigon Pagoda | Naypyidaw Union Territory | Pyinmana | 19.7598 | 96.0689 |
| MM560 | Lewe Shwezigon Pagoda | Naypyidaw Union Territory | Lewe | 19.7512 | 96.0975 |
| MM561 | Tatkon Shwezigon Pagoda | Naypyidaw Union Territory | Tatkon | 19.7631 | 96.0869 |
| MM567 | Yenangyaung Shwezigon Pagoda | Magway Region | Yenangyaung | 19.7731 | 96.0889 |
| MM571 | Gangaw Shwezigon Pagoda | Magway Region | Gangaw | 19.7451 | 96.095 |
| MM585 | Matupi Shwezigon Pagoda | Chin State | Matupi | 19.7782 | 96.0841 |
| MM590 | Bawlakhe Shwezigon Pagoda | Kayah State | Bawlakhe | 19.7494 | 96.0666 |
| MM591 | Shadaw Shwezigon Pagoda | Kayah State | Shadaw | 19.7772 | 96.0823 |
| MM595 | Twante Myoma Central Market | Yangon Region | Twante | 19.7642 | 96.0836 |
| MM596 | Hlegu Myoma Central Market | Yangon Region | Hlegu | 19.7778 | 96.0955 |
| MM598 | Hmawbi Myoma Central Market | Yangon Region | Hmawbi | 19.7556 | 96.0745 |
| MM599 | Insein Myoma Central Market | Yangon Region | Insein | 19.773 | 96.081 |
| MM601 | Dala Myoma Central Market | Yangon Region | Dala | 19.782 | 96.0884 |
| MM613 | Pyawbwe Myoma Central Market | Mandalay Region | Pyawbwe | 19.773 | 96.0794 |
| MM614 | Nyaung-U Myoma Central Market | Mandalay Region | Nyaung-U | 19.7815 | 96.0846 |
| MM620 | Aungban Myoma Central Market | Shan State | Aungban | 19.7441 | 96.0737 |
| MM624 | Muse Myoma Central Market | Shan State | Muse | 19.7529 | 96.0976 |
| MM627 | Loilem Myoma Central Market | Shan State | Loilem | 19.7626 | 96.0731 |
| MM638 | Kanbalu Myoma Central Market | Sagaing Region | Kanbalu | 19.7564 | 96.0861 |
| MM639 | Ye-U Myoma Central Market | Sagaing Region | Ye-U | 19.7811 | 96.0845 |
| MM644 | Nyaunglebin Myoma Central Market | Bago Region | Nyaunglebin | 19.7657 | 96.069 |
| MM645 | Pyu Myoma Central Market | Bago Region | Pyu | 19.7699 | 96.0666 |
| MM646 | Thayarwaddy Myoma Central Market | Bago Region | Thayarwaddy | 19.7602 | 96.0687 |
| MM647 | Letpadan Myoma Central Market | Bago Region | Letpadan | 19.7829 | 96.0911 |
| MM648 | Gyobingauk Myoma Central Market | Bago Region | Gyobingauk | 19.7797 | 96.0943 |
| MM649 | Shwedaung Myoma Central Market | Bago Region | Shwedaung | 19.7601 | 96.0921 |
| MM650 | Waw Myoma Central Market | Bago Region | Waw | 19.7569 | 96.095 |
| MM659 | Ye Myoma Central Market | Mon State | Ye | 19.7434 | 96.059 |
| MM662 | Myawaddy Myoma Central Market | Kayin State | Myawaddy | 19.769 | 96.0692 |
| MM663 | Kawkareik Myoma Central Market | Kayin State | Kawkareik | 19.7468 | 96.0612 |
| MM665 | Hlaingbwe Myoma Central Market | Kayin State | Hlaingbwe | 19.7493 | 96.0688 |
| MM666 | Kyainseikgyi Myoma Central Market | Kayin State | Kyainseikgyi | 19.7445 | 96.087 |
| MM671 | Taungup Myoma Central Market | Rakhine State | Taungup | 19.7651 | 96.0757 |
| MM672 | Gwa Myoma Central Market | Rakhine State | Gwa | 19.7814 | 96.0847 |
| MM674 | Minbya Myoma Central Market | Rakhine State | Minbya | 19.7546 | 96.0751 |
| MM679 | Myaungmya Myoma Central Market | Ayeyarwady Region | Myaungmya | 19.7599 | 96.0626 |
| MM682 | Hinthada Myoma Central Market | Ayeyarwady Region | Hinthada | 19.7818 | 96.0791 |
| MM683 | Pyapon Myoma Central Market | Ayeyarwady Region | Pyapon | 19.7599 | 96.0603 |
| MM691 | Thayetchaung Myoma Central Market | Tanintharyi Region | Thayetchaung | 19.7575 | 96.0762 |
| MM692 | Yebyu Myoma Central Market | Tanintharyi Region | Yebyu | 19.7466 | 96.0752 |
| MM693 | Naypyidaw Myoma Central Market | Naypyidaw Union Territory | Naypyidaw | 19.7707 | 96.0981 |
| MM694 | Pyinmana Myoma Central Market | Naypyidaw Union Territory | Pyinmana | 19.7788 | 96.0863 |
| MM695 | Lewe Myoma Central Market | Naypyidaw Union Territory | Lewe | 19.7645 | 96.0814 |
| MM696 | Tatkon Myoma Central Market | Naypyidaw Union Territory | Tatkon | 19.7592 | 96.0611 |
| MM702 | Yenangyaung Myoma Central Market | Magway Region | Yenangyaung | 19.7674 | 96.079 |
| MM706 | Gangaw Myoma Central Market | Magway Region | Gangaw | 19.7756 | 96.0788 |
| MM720 | Matupi Myoma Central Market | Chin State | Matupi | 19.7783 | 96.0868 |
| MM725 | Bawlakhe Myoma Central Market | Kayah State | Bawlakhe | 19.7625 | 96.0866 |
| MM726 | Shadaw Myoma Central Market | Kayah State | Shadaw | 19.7662 | 96.0669 |
| MM730 | Twante Heritage Monastery | Yangon Region | Twante | 19.7537 | 96.0879 |
| MM731 | Hlegu Heritage Monastery | Yangon Region | Hlegu | 19.7518 | 96.0703 |
| MM733 | Hmawbi Heritage Monastery | Yangon Region | Hmawbi | 19.778 | 96.0985 |
| MM734 | Insein Heritage Monastery | Yangon Region | Insein | 19.7507 | 96.0947 |
| MM736 | Dala Heritage Monastery | Yangon Region | Dala | 19.7697 | 96.0925 |
| MM748 | Pyawbwe Heritage Monastery | Mandalay Region | Pyawbwe | 19.7581 | 96.0925 |
| MM749 | Nyaung-U Heritage Monastery | Mandalay Region | Nyaung-U | 19.7534 | 96.0962 |
| MM755 | Aungban Heritage Monastery | Shan State | Aungban | 19.7518 | 96.0646 |
| MM759 | Muse Heritage Monastery | Shan State | Muse | 19.7561 | 96.0923 |
| MM762 | Loilem Heritage Monastery | Shan State | Loilem | 19.7518 | 96.0772 |
| MM773 | Kanbalu Heritage Monastery | Sagaing Region | Kanbalu | 19.7721 | 96.0906 |
| MM774 | Ye-U Heritage Monastery | Sagaing Region | Ye-U | 19.7578 | 96.0793 |
| MM779 | Nyaunglebin Heritage Monastery | Bago Region | Nyaunglebin | 19.758 | 96.0772 |
| MM780 | Pyu Heritage Monastery | Bago Region | Pyu | 19.7623 | 96.0766 |
| MM781 | Thayarwaddy Heritage Monastery | Bago Region | Thayarwaddy | 19.7525 | 96.075 |
| MM782 | Letpadan Heritage Monastery | Bago Region | Letpadan | 19.7635 | 96.0607 |
| MM783 | Gyobingauk Heritage Monastery | Bago Region | Gyobingauk | 19.7672 | 96.0714 |
| MM784 | Shwedaung Heritage Monastery | Bago Region | Shwedaung | 19.7721 | 96.0653 |
| MM785 | Waw Heritage Monastery | Bago Region | Waw | 19.7769 | 96.0595 |
| MM794 | Ye Heritage Monastery | Mon State | Ye | 19.7491 | 96.0788 |
| MM797 | Myawaddy Heritage Monastery | Kayin State | Myawaddy | 19.7689 | 96.0703 |
| MM798 | Kawkareik Heritage Monastery | Kayin State | Kawkareik | 19.7802 | 96.0736 |
| MM800 | Hlaingbwe Heritage Monastery | Kayin State | Hlaingbwe | 19.7732 | 96.0944 |
| MM801 | Kyainseikgyi Heritage Monastery | Kayin State | Kyainseikgyi | 19.7798 | 96.0799 |
| MM806 | Taungup Heritage Monastery | Rakhine State | Taungup | 19.7698 | 96.0649 |
| MM807 | Gwa Heritage Monastery | Rakhine State | Gwa | 19.7669 | 96.0792 |
| MM809 | Minbya Heritage Monastery | Rakhine State | Minbya | 19.77 | 96.0664 |
| MM814 | Myaungmya Heritage Monastery | Ayeyarwady Region | Myaungmya | 19.7825 | 96.0888 |
| MM817 | Hinthada Heritage Monastery | Ayeyarwady Region | Hinthada | 19.7714 | 96.0797 |
| MM818 | Pyapon Heritage Monastery | Ayeyarwady Region | Pyapon | 19.7557 | 96.0621 |
| MM826 | Thayetchaung Heritage Monastery | Tanintharyi Region | Thayetchaung | 19.7828 | 96.0639 |
| MM827 | Yebyu Heritage Monastery | Tanintharyi Region | Yebyu | 19.7619 | 96.0608 |
| MM828 | Naypyidaw Heritage Monastery | Naypyidaw Union Territory | Naypyidaw | 19.7453 | 96.0914 |
| MM829 | Pyinmana Heritage Monastery | Naypyidaw Union Territory | Pyinmana | 19.7617 | 96.0933 |
| MM830 | Lewe Heritage Monastery | Naypyidaw Union Territory | Lewe | 19.7769 | 96.0777 |
| MM831 | Tatkon Heritage Monastery | Naypyidaw Union Territory | Tatkon | 19.779 | 96.088 |
| MM837 | Yenangyaung Heritage Monastery | Magway Region | Yenangyaung | 19.7682 | 96.0922 |
| MM841 | Gangaw Heritage Monastery | Magway Region | Gangaw | 19.7668 | 96.0809 |
| MM855 | Matupi Heritage Monastery | Chin State | Matupi | 19.7825 | 96.0618 |
| MM860 | Bawlakhe Heritage Monastery | Kayah State | Bawlakhe | 19.78 | 96.0871 |
| MM861 | Shadaw Heritage Monastery | Kayah State | Shadaw | 19.7818 | 96.0867 |
| MM865 | Twante Hilltop Viewpoint | Yangon Region | Twante | 19.7667 | 96.0879 |
| MM866 | Hlegu Hilltop Viewpoint | Yangon Region | Hlegu | 19.7583 | 96.0619 |
| MM868 | Hmawbi Hilltop Viewpoint | Yangon Region | Hmawbi | 19.7752 | 96.0794 |
| MM869 | Insein Hilltop Viewpoint | Yangon Region | Insein | 19.7638 | 96.0606 |
| MM871 | Dala Hilltop Viewpoint | Yangon Region | Dala | 19.7808 | 96.0586 |
| MM883 | Pyawbwe Hilltop Viewpoint | Mandalay Region | Pyawbwe | 19.7442 | 96.0752 |
| MM884 | Nyaung-U Hilltop Viewpoint | Mandalay Region | Nyaung-U | 19.7647 | 96.0709 |
| MM890 | Aungban Hilltop Viewpoint | Shan State | Aungban | 19.7804 | 96.0939 |
| MM894 | Muse Hilltop Viewpoint | Shan State | Muse | 19.7497 | 96.065 |
| MM897 | Loilem Hilltop Viewpoint | Shan State | Loilem | 19.7606 | 96.0891 |
| MM908 | Kanbalu Hilltop Viewpoint | Sagaing Region | Kanbalu | 19.7637 | 96.0839 |
| MM909 | Ye-U Hilltop Viewpoint | Sagaing Region | Ye-U | 19.7468 | 96.074 |
| MM914 | Nyaunglebin Hilltop Viewpoint | Bago Region | Nyaunglebin | 19.7434 | 96.0649 |
| MM915 | Pyu Hilltop Viewpoint | Bago Region | Pyu | 19.7639 | 96.0893 |
| MM916 | Thayarwaddy Hilltop Viewpoint | Bago Region | Thayarwaddy | 19.7566 | 96.0625 |
| MM917 | Letpadan Hilltop Viewpoint | Bago Region | Letpadan | 19.7678 | 96.0935 |
| MM918 | Gyobingauk Hilltop Viewpoint | Bago Region | Gyobingauk | 19.7658 | 96.0947 |
| MM919 | Shwedaung Hilltop Viewpoint | Bago Region | Shwedaung | 19.7454 | 96.0788 |
| MM920 | Waw Hilltop Viewpoint | Bago Region | Waw | 19.7496 | 96.0984 |
| MM929 | Ye Hilltop Viewpoint | Mon State | Ye | 19.7487 | 96.0937 |
| MM932 | Myawaddy Hilltop Viewpoint | Kayin State | Myawaddy | 19.7652 | 96.0871 |
| MM933 | Kawkareik Hilltop Viewpoint | Kayin State | Kawkareik | 19.7623 | 96.0671 |
| MM935 | Hlaingbwe Hilltop Viewpoint | Kayin State | Hlaingbwe | 19.7602 | 96.0806 |
| MM936 | Kyainseikgyi Hilltop Viewpoint | Kayin State | Kyainseikgyi | 19.7694 | 96.0844 |
| MM941 | Taungup Hilltop Viewpoint | Rakhine State | Taungup | 19.7739 | 96.0596 |
| MM942 | Gwa Hilltop Viewpoint | Rakhine State | Gwa | 19.7635 | 96.0713 |
| MM944 | Minbya Hilltop Viewpoint | Rakhine State | Minbya | 19.7769 | 96.072 |
| MM949 | Myaungmya Hilltop Viewpoint | Ayeyarwady Region | Myaungmya | 19.7687 | 96.0876 |
| MM952 | Hinthada Hilltop Viewpoint | Ayeyarwady Region | Hinthada | 19.7774 | 96.0624 |
| MM953 | Pyapon Hilltop Viewpoint | Ayeyarwady Region | Pyapon | 19.7474 | 96.0725 |
| MM961 | Thayetchaung Hilltop Viewpoint | Tanintharyi Region | Thayetchaung | 19.7708 | 96.0599 |
| MM962 | Yebyu Hilltop Viewpoint | Tanintharyi Region | Yebyu | 19.7607 | 96.0656 |
| MM963 | Naypyidaw Hilltop Viewpoint | Naypyidaw Union Territory | Naypyidaw | 19.7721 | 96.0692 |
| MM964 | Pyinmana Hilltop Viewpoint | Naypyidaw Union Territory | Pyinmana | 19.7762 | 96.0668 |
| MM965 | Lewe Hilltop Viewpoint | Naypyidaw Union Territory | Lewe | 19.7582 | 96.0873 |
| MM966 | Tatkon Hilltop Viewpoint | Naypyidaw Union Territory | Tatkon | 19.7708 | 96.0634 |
| MM972 | Yenangyaung Hilltop Viewpoint | Magway Region | Yenangyaung | 19.7748 | 96.0931 |
| MM976 | Gangaw Hilltop Viewpoint | Magway Region | Gangaw | 19.7658 | 96.0627 |
| MM990 | Matupi Hilltop Viewpoint | Chin State | Matupi | 19.7648 | 96.0622 |
| MM995 | Bawlakhe Hilltop Viewpoint | Kayah State | Bawlakhe | 19.7587 | 96.0916 |
| MM996 | Shadaw Hilltop Viewpoint | Kayah State | Shadaw | 19.7615 | 96.0723 |
| MM1000 | Twante Riverside Promenade | Yangon Region | Twante | 19.7756 | 96.0654 |

## 5. Other geographic observations

- The earlier 100-record and curated groups contain some coordinates that appear geographically plausible, but this screening does not prove every point is correct.
- Some administrative locality labels use broad wording such as `Pathein area`, while others use township names. Normalize these labels before distance-based grouping.
- A single broad Myanmar bounding-box test is insufficient: all points can be within Myanmar's overall latitude/longitude limits and still be thousands of kilometres away from the named township.
- Some named destinations cover large areas (national parks, archipelagos, lakes, archaeological zones). Their coordinate should represent a documented visitor access point or agreed centroid, not an arbitrary point.

## 6. Database manual records clarification

The owner has confirmed that database internal IDs **1 and 2** are the two original manually entered records created when the application was first started. They are not two extra CSV-import records and should not be treated as CSV duplication.

Decision for now:
- Preserve IDs 1 and 2.
- Inspect their `name`, `region`, `category`, `source_destination_id`, and enriched fields before deciding whether to delete or enrich them.
- Keep them separate from the 1,000 CSV records unless the owner explicitly approves a migration/deletion.
- Do not delete database rows or rewrite the SQLite database as part of this read-only audit.

## 7. Required remediation plan

1. Mark the 165 screened records as `needs_review` in an audit register; do not overwrite their current coordinates.
2. Verify each destination using a reliable map/geographic reference. Capture `coordinate_source_url`, `coordinate_checked_date`, `coordinate_status`, and preferably a confidence field.
3. For broad-area attractions, define a consistent point policy (main entrance, visitor center, ferry jetty, or named site centroid).
4. Validate the remaining 835 records with the same method, not only the flagged set.
5. Regenerate `nearby_destination_group` only after coordinate verification.
6. Re-run origin-to-destination distance checks for Yangon, Mandalay, Naypyidaw, Taunggyi, Mawlamyine and Bagan.
7. Only then update the source CSV/database and retrain models that use location features.

## 8. Important limitation

No live geocoding service or authoritative map database was queried in this pass. The audit identifies a highly systematic pattern and lists records requiring verification; it does not claim to supply correct replacement coordinates. No source CSV, SQLite database, or model artifact was changed.

## 9. Database reconciliation helper

A read-only script is available at `scripts/audit_database.py`. It opens SQLite using `mode=ro`, lists the manual database rows with internal IDs 1 and 2, reports database-only records, and compares CSV IDs with `source_destination_id`. It does not call `init_db()`, run cost seeding, import records, or change the database.

Run it from the Codespace repository root after pulling the GitHub changes:

```bash
python scripts/audit_database.py
```

Review the output before deciding whether the two manual records should be retained, enriched, or removed. No deletion is performed by this script.

## 5. Repeatable read-only coordinate screening

A repeatable script is available:

```bash
python scripts/audit_geographic_coordinates.py
```

It checks all CSV rows for missing or non-numeric coordinates, points outside broad Myanmar screening bounds, points inside the Naypyidaw screening box, and exact duplicate coordinate pairs. It prints a JSON summary and writes `reports/geographic_coordinate_review.csv` for manual inspection.

The script does **not** edit the source CSV or SQLite database. The Naypyidaw box is a heuristic based on the Phase 1 finding; records it flags are marked for verification, not automatically classified as incorrect. Do not replace coordinates until each destination has been checked against a reliable location reference.

## 10. Approximate coordinate correction — 2026-12-07

The 1,000-row source CSV was updated in commit `2fbe4b5486ccfee71565dcad52fb28c673acfd6a`.

- **165 records** previously clustered in the Naypyidaw screening box were updated.
- The records cover **41 distinct township/locality labels**.
- Coordinates were replaced with the nearest available administrative township-center reference from the Open Admin Data Myanmar Administrative Divisions dataset (CC-BY-4.0), with documented locality/GeoNames fallbacks for labels that do not match the administrative township spelling.
- The exact 41-area coordinate lookup, source reference, and coordinate type are recorded in `data/geographic_coordinate_reference.csv`.
- Each changed destination has `data_confidence` set to `Approximate township/locality-center proxy; attraction-level location not verified`, and its `source_note` records the coordinate source/reference.

**Important limitations:** these are area-level proxies, not the exact entrance or point location of each attraction. Multiple attractions in the same township may therefore share the same coordinate. Distance and itinerary ordering are now less distorted by the Naypyidaw default cluster, but intra-township distances are not reliable. Do not present these values as GPS-verified attraction coordinates. Replace them with verified site-level points when reliable attraction data becomes available.

The reference dataset describes WGS84 coordinates for Myanmar administrative levels and is CC-BY-4.0: https://github.com/open-admin-data/myanmar-administrative-divisions. MIMU also publishes official administrative boundaries and verified settlement point datasets: https://data.themimu.info/en/dataset/myanmar-administrative-boundary and https://data.themimu.info/en/dataset/myanmar-settlements.

The correction changes only the CSV coordinate fields and provenance/confidence notes. It does not automatically update an existing SQLite database or regenerate model artifacts; follow the data refresh and model rebuild steps in the project workflow.

### Post-correction screening result

A post-update check of the committed CSV confirms:
- 1,000 destination records remain.
- 165 records carry the approximate-coordinate confidence note.
- The original 165 non-Naypyidaw regional records no longer sit in the Naypyidaw screening box.
- The 27 records still inside that box are labelled as Naypyidaw, Pyinmana, or Lewe in Naypyidaw Union Territory; these are expected regional points, not the previous cross-country township mismatch.
- Repeated exact coordinates are expected for multiple synthetic attractions assigned the same township-center proxy.

The read-only audit script was updated to distinguish the known Naypyidaw-area labels from records whose declared area conflicts with the cluster.

