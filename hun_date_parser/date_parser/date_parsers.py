import re
import calendar
from typing import Dict, List, Any, Union
from datetime import datetime, timedelta, date
from dateutil.relativedelta import relativedelta

from .patterns import (R_ISO_DATE, R_REV_ISO_DATE, R_NAMED_MONTH, R_TODAY, R_TOMORROW, R_NTOMORROW, R_YESTERDAY,
                       R_NYESTERDAY, R_WEEKDAY, R_WEEK, R_YEAR, R_NDAYS_FROM_NOW, R_NWEEKS_FROM_NOW, R_NHOURS_FROM_NOW,
                       R_NMINS_FROM_NOW, R_RELATIVE_MONTH, R_NMINS_PRIOR_NOW, R_NDAYS_PRIOR_NOW, R_NHOURS_PRIOR_NOW,
                       R_NWEEKS_PRIOR_NOW, R_IN_PAST_PERIOD_MINS, R_IN_PAST_PERIOD_HOURS, R_IN_PAST_PERIOD_DAYS,
                       R_IN_PAST_PERIOD_WEEKS, R_IN_PAST_PERIOD_MONTHS, R_IN_PAST_PERIOD_YEARS,
                       R_N_WEEKS, R_N_DAYS, R_TOLIG_IMPLIED_END, R_NAMED_MONTH_SME, R_DAYNUM_SUFFIX, R_DAYNAME)
from hun_date_parser.utils import (remove_accent, word_to_num, Year, Month, Week, Day, Hour, Minute,
                                   StartDay, EndDay, is_year_realistic,
                                   OverrideTopWithNow, DayOffset, SearchScopes, return_on_value_error)


# TODO: Update typing
# class DateParts(TypedDict):
#     match: str
#     date_parts: List[DateTimePartConatiner]


def match_iso_date(s: str,
                   realistic_year_restriction: bool = True) -> List[Dict[str, Any]]:
    """
    Match ISO date-like format.
    :param s: textual input
    :param realistic_year_restriction: whether to restrict year candidate to 1900-->2100 range
    :return: tuple of date parts
    """

    pattern = r'\b\d{4} (darab|forint|huf|eur|usd|ft|fo)\b'
    s_cleaned = re.sub(pattern, '', s.lower())

    match_rev = re.finditer(R_REV_ISO_DATE, s_cleaned)
    match = re.finditer(R_ISO_DATE, s_cleaned)

    res = []

    # Process reverse ISO date matches first
    for match_obj in match_rev:
        group = match_obj.groups()
        group_nums = [int(m.lstrip('0')) for m in group if m and m.lstrip('0')]

        if realistic_year_restriction and not is_year_realistic(group_nums[2]):
            continue

        res.append({'match': group_nums,
                    'match_text': match_obj.group(0),
                    'match_start': match_obj.start(),
                    'match_end': match_obj.end(),
                    'date_parts': [Year(group_nums[2], 'match_iso_date'),
                                   Month(group_nums[1], 'match_iso_date'),
                                   Day(group_nums[0], 'match_iso_date')]})

    # If no reverse matches, process regular ISO date matches
    if not res:
        for match_obj in match:
            group = match_obj.groups()
            group_nums = [int(m.lstrip('0')) for m in group if m and m.lstrip('0')]

            if not group_nums:
                continue

            if realistic_year_restriction and not is_year_realistic(group_nums[0]):
                continue

            date_parts: List[Union[Year, Month, Day]] = []
            if len(group_nums) >= 1:
                date_parts.append(Year(group_nums[0], 'match_iso_date'))
            if len(group_nums) >= 2:
                date_parts.append(Month(group_nums[1], 'match_iso_date'))
            if len(group_nums) >= 3:
                date_parts.append(Day(group_nums[2], 'match_iso_date'))

            res.append({'match': group_nums,
                        'match_text': match_obj.group(0),
                        'match_start': match_obj.start(),
                        'match_end': match_obj.end(),
                        'date_parts': date_parts})

    return res


@return_on_value_error([])
def match_named_month(s: str, now: datetime,
                      search_scope: SearchScopes = SearchScopes.NOT_RESTRICTED) -> List[Dict[str, Any]]:
    def has_month_already_pass(now, month):
        return month < now.month

    # If any of these other rules match, prefer those...
    if re.findall(R_TOLIG_IMPLIED_END, s) or re.findall(R_NAMED_MONTH_SME, s):
        return []

    matches = re.finditer(R_NAMED_MONTH, s)
    months = ['jan', 'feb', 'mar', 'apr', 'maj', 'jun', 'jul', 'aug', 'szep', 'okt', 'nov', 'dec']

    res = []

    for match_obj in matches:
        group = match_obj.groups()
        group = (group[0], group[1], group[2].lstrip('0')) if group[2] else (group[0], group[1], '')

        group_res: Dict[str, Any] = {'match': group,
                                     'match_text': match_obj.group(0),
                                     'match_start': match_obj.start(),
                                     'match_end': match_obj.end(),
                                     'date_parts': []}

        month_detected = None
        for i, month in enumerate(months):
            if month in remove_accent(group[1]):
                group_res['date_parts'].append(Month(i + 1, 'named_month'))
                month_detected = i + 1
                break

        day_detected = None
        if bool(group[2] and group[2].strip(" ")) and month_detected is not None:
            day_num = word_to_num(group[2])
            if day_num != -1:
                day_detected = day_num
                group_res['date_parts'].append(Day(day_detected, 'named_month'))

        detected_date_assumed_horizont = None
        if month_detected is not None and day_detected is not None:
            detected_month_day = date(now.year, month_detected, day_detected)
            if detected_month_day == now.date():
                detected_date_assumed_horizont = "current"
            elif detected_month_day < now.date():
                detected_date_assumed_horizont = "past"
            else:
                detected_date_assumed_horizont = "future"
        elif month_detected is not None:
            if now.month == month_detected:
                detected_date_assumed_horizont = "current"
            elif has_month_already_pass(now, month_detected):
                detected_date_assumed_horizont = "past"
            else:
                detected_date_assumed_horizont = "future"

        if month_detected is None:
            continue

        if bool(group[0] and group[0].strip(" ")):
            if ('jovo' in remove_accent(group[0])
                    # hack
                    and 'jovok' not in remove_accent(group[0])):
                group_res['date_parts'].append(Year(now.year + 1, 'named_month'))
            elif 'tavaly' in remove_accent(group[0]):
                group_res['date_parts'].append(Year(now.year - 1, 'named_month'))
        else:
            if search_scope == SearchScopes.FUTURE_DAY and detected_date_assumed_horizont == "past":
                group_res['date_parts'].append(Year(now.year + 1, 'named_month'))
            elif search_scope == SearchScopes.PAST_SEARCH and detected_date_assumed_horizont == "future":
                group_res['date_parts'].append(Year(now.year - 1, 'named_month'))

        res.append(group_res)

    return res


def match_relative_day(s: str, now: datetime) -> List[Dict[str, Any]]:
    patterns = [R_TODAY, R_TOMORROW, R_NTOMORROW, R_YESTERDAY, R_NYESTERDAY]

    res = []
    for pattern in patterns:
        for match_obj in re.finditer(pattern, s):
            group = match_obj.groups()
            if group:
                group_text = [m for m in group if m][0]
            else:
                group_text = match_obj.group(0)

            match_data = {
                'match': group_text,
                'match_text': match_obj.group(0),
                'match_start': match_obj.start(),
                'match_end': match_obj.end(),
                'date_parts': []
            }

            if 'ma' in group_text or 'má' in group_text:
                match_data['date_parts'] = [Year(now.year, 'relative_day'), Month(now.month, 'relative_day'),
                                            Day(now.day, 'relative_day')]
            elif 'holnapu' in group_text:
                tom2 = now + timedelta(days=2)
                match_data['date_parts'] = [Year(tom2.year, 'relative_day'), Month(tom2.month, 'relative_day'),
                                            Day(tom2.day, 'relative_day')]
            elif 'holnap' in group_text:
                tom = now + timedelta(days=1)
                match_data['date_parts'] = [Year(tom.year, 'relative_day'), Month(tom.month, 'relative_day'),
                                            Day(tom.day, 'relative_day')]
            elif 'tegnapel' in group_text:
                yes2 = now - timedelta(days=2)
                match_data['date_parts'] = [Year(yes2.year, 'relative_day'), Month(yes2.month, 'relative_day'),
                                            Day(yes2.day, 'relative_day')]
            elif 'tegnap' in group_text:
                yes = now - timedelta(days=1)
                match_data['date_parts'] = [Year(yes.year, 'relative_day'), Month(yes.month, 'relative_day'),
                                            Day(yes.day, 'relative_day')]

            res.append(match_data)

    return res


def match_weekday(s: str, now: datetime,
                  search_scope: SearchScopes = SearchScopes.NOT_RESTRICTED) -> List[Dict[str, Any]]:
    matches = re.finditer(R_WEEKDAY, s)

    res = []
    for match_obj in matches:
        week, count, day = match_obj.groups()
        start = match_obj.start()
        n_weeks = word_to_num(count) if count else 0
        if n_weeks == -1:
            # An unrecognized count leaves only the weekday as a match.
            start = match_obj.start('day')
            n_weeks = 0
        elif count:
            week = count
        elif week and 'jovo' in remove_accent(week):
            n_weeks = 1
        elif week and ('mult' in remove_accent(week) or 'elozo' in remove_accent(week)):
            n_weeks = -1

        date_parts: Dict[str, Any] = {
            'match': (week, day),
            'match_text': s[start:match_obj.end()],
            'match_start': start,
            'match_end': match_obj.end(),
            'date_parts': []
        }

        def to_next_week(dt):
            if dt.date() < now.date():
                return dt + timedelta(days=7)
            return dt

        def to_last_week(dt):
            if dt.date() > now.date():
                return dt - timedelta(days=7)
            return dt

        def get_day_of_week(w, d):
            return ((now - timedelta(days=now.weekday())) + timedelta(days=w * 7)) + timedelta(days=d)

        day_num = -1
        if day and 'hetfo' in remove_accent(day):
            day_num = 0
        elif day and 'kedd' in remove_accent(day):
            day_num = 1
        elif day and 'szerda' in remove_accent(day):
            day_num = 2
        elif day and 'csut' in remove_accent(day):
            day_num = 3
        elif day and 'pent' in remove_accent(day):
            day_num = 4
        elif day and 'szom' in remove_accent(day):
            day_num = 5
        elif day and 'vas' in remove_accent(day):
            day_num = 6

        if day_num != -1:
            if search_scope == SearchScopes.PAST_SEARCH:
                if n_weeks == 0:
                    target_day = to_last_week(get_day_of_week(n_weeks, day_num))
                else:
                    target_day = get_day_of_week(n_weeks, day_num)
            elif search_scope == SearchScopes.FUTURE_DAY:
                if n_weeks == 0:
                    target_day = to_next_week(get_day_of_week(n_weeks, day_num))
                else:
                    target_day = get_day_of_week(n_weeks, day_num)
            else:
                target_day = get_day_of_week(n_weeks, day_num)

            date_parts['date_parts'] = [Year(target_day.year, 'weekday'),
                                        Month(target_day.month, 'weekday'),
                                        Day(target_day.day, 'weekday')]

        res.append(date_parts)

    return res


def match_week(s: str, now: datetime) -> List[Dict[str, Any]]:
    matches = re.finditer(R_WEEK, s)

    res = []
    for match_obj in matches:
        group = match_obj.group(0)

        date_parts: Dict[str, Any] = {
            'match': group,
            'match_text': match_obj.group(0),
            'match_start': match_obj.start(),
            'match_end': match_obj.end(),
            'date_parts': []
        }

        if 'ez' in group:
            y, w = now.isocalendar()[0:2]
            date_parts['date_parts'].extend([Year(y, 'week'), Week(w, 'week')])
        elif 'jovo' in remove_accent(group):
            y, w = (now + timedelta(days=7)).isocalendar()[0:2]
            date_parts['date_parts'].extend([Year(y, 'week'), Week(w, 'week')])
        elif 'mult' in remove_accent(group) or 'elozo' in remove_accent(group):
            y, w = (now - timedelta(days=7)).isocalendar()[0:2]
            date_parts['date_parts'].extend([Year(y, 'week'), Week(w, 'week')])

        res.append(date_parts)

    return res


def match_n_periods_compared_to_now(s: str, now: datetime) -> List[Dict[str, Any]]:
    fn = 'n_date_periods_compared_to_now'

    regexes = [
        (R_NWEEKS_FROM_NOW, 'w', 'future'),
        (R_NDAYS_FROM_NOW, 'd', 'future'),
        (R_NHOURS_FROM_NOW, 'h', 'future'),
        (R_NMINS_FROM_NOW, 'm', 'future'),
        (R_NWEEKS_PRIOR_NOW, 'w', 'past'),
        (R_NDAYS_PRIOR_NOW, 'd', 'past'),
        (R_NHOURS_PRIOR_NOW, 'h', 'past'),
        (R_NMINS_PRIOR_NOW, 'm', 'past'),
    ]
    res = []

    for regex, freq, before_or_after in regexes:
        multiplier = -1 if before_or_after == "past" else 1
        matches = re.finditer(regex, s)
        for match_obj in matches:
            group = match_obj.groups()

            date_parts: Dict[str, Any] = {
                'match': group,
                'match_text': match_obj.group(0),
                'match_start': match_obj.start(),
                'match_end': match_obj.end(),
                'date_parts': []
            }

            n_str = group[1]
            if n_str:
                n = word_to_num(n_str)

                if n == -1:
                    continue

                if freq == 'w':
                    res_dt = (now + timedelta(days=multiplier * 7 * n))
                    y, m, d = res_dt.year, res_dt.month, res_dt.day
                    date_parts['date_parts'].extend([Year(y, fn), Month(m, fn), Day(d, fn)])
                elif freq == 'd':
                    res_dt = (now + timedelta(days=multiplier * n))
                    y, m, d = res_dt.year, res_dt.month, res_dt.day
                    date_parts['date_parts'].extend([Year(y, fn), Month(m, fn), Day(d, fn)])
                elif freq == 'h':
                    res_dt = (now + timedelta(hours=multiplier * n))
                    y, m, d, h = res_dt.year, res_dt.month, res_dt.day, res_dt.hour
                    date_parts['date_parts'].extend([Year(y, fn), Month(m, fn), Day(d, fn), Hour(h, fn)])
                elif freq == 'm':
                    res_dt = (now + timedelta(minutes=multiplier * n))
                    y, mo, d, h, mi = res_dt.year, res_dt.month, res_dt.day, res_dt.hour, res_dt.minute
                    date_parts['date_parts'].extend([Year(y, fn), Month(mo, fn),
                                                     Day(d, fn), Hour(h, fn), Minute(mi, fn)])

            res.append(date_parts)

    return res


def match_named_year(s: str, now: datetime) -> List[Dict[str, Any]]:
    matches = re.finditer(R_YEAR, s)

    res = []
    for match_obj in matches:
        group = match_obj.group(0)

        date_parts: Dict[str, Any] = {
            'match': group,
            'match_text': match_obj.group(0),
            'match_start': match_obj.start(),
            'match_end': match_obj.end(),
            'date_parts': []
        }

        if 'tavalyelott' in remove_accent(group):
            date_parts['date_parts'] = [Year(now.year - 2, 'named_year')]
        elif ('tavaly' in remove_accent(group) or 'elozo ev' in remove_accent(group) or
              'mult ev' in remove_accent(group)):
            date_parts['date_parts'] = [Year(now.year - 1, 'named_year')]
        elif (
                'iden' in remove_accent(group) or
                'idei' in remove_accent(group) or
                'ebben az evben' in remove_accent(group) or
                'ettol az ev' in remove_accent(group) or
                'erre az ev' in remove_accent(group) or
                'idei ev' in remove_accent(group)
        ):
            date_parts['date_parts'] = [Year(now.year, 'named_year')]
        elif 'jovo' in remove_accent(group):
            date_parts['date_parts'] = [Year(now.year + 1, 'named_year')]
        elif 'mulva' in remove_accent(group):
            num_after = word_to_num(group)

            if num_after == -1:
                continue

            if num_after != -1:
                date_parts['date_parts'] = [Year(now.year + num_after, 'named_year')]
        elif 'ezelott' in remove_accent(group) or 'korabban' in remove_accent(group):
            num_before = word_to_num(group)

            if num_before == -1:
                continue

            if num_before != -1:
                date_parts['date_parts'] = [Year(now.year - num_before, 'named_year')]

        res.append(date_parts)

    return res


def match_relative_month(s: str, now: datetime) -> List[Dict[str, Any]]:
    matches = re.finditer(R_RELATIVE_MONTH, s)

    res = []
    for match_obj in matches:
        group = match_obj.group(0)

        date_parts: Dict[str, Any] = {
            'match': group,
            'match_text': match_obj.group(0),
            'match_start': match_obj.start(),
            'match_end': match_obj.end(),
            'date_parts': []
        }

        if ('mult' in remove_accent(group)
                or 'elozo' in remove_accent(group)
                or 'utolso' in remove_accent(group)
                or 'utobbi' in remove_accent(group)):
            prev_month = now.date() + relativedelta(months=-1)
            date_parts['date_parts'] = [Year(prev_month.year, 'relative_month'),
                                        Month(prev_month.month, 'relative_month')]
        elif (remove_accent(group).startswith("ezen")
              or 'ebben' in remove_accent(group)
              or 'aktualis' in remove_accent(group)):
            date_parts['date_parts'] = [Year(now.year, 'relative_month'), Month(now.month, 'relative_month')]
        elif ('jovo' in remove_accent(group)
              or 'kovetkez' in remove_accent(group)):
            next_month = now.date() + relativedelta(months=1)
            date_parts['date_parts'] = [Year(next_month.year, 'relative_month'),
                                        Month(next_month.month, 'relative_month')]

        res.append(date_parts)

    return res


def match_in_past_n_periods(s: str, now: datetime) -> List[Dict[str, Any]]:
    fn = 'in_past_n_periods'

    regexes = [
        (R_IN_PAST_PERIOD_YEARS, 'year', 'past'),
        (R_IN_PAST_PERIOD_MONTHS, 'month', 'past'),
        (R_IN_PAST_PERIOD_WEEKS, 'week', 'past'),
        (R_IN_PAST_PERIOD_DAYS, 'day', 'past'),
        (R_IN_PAST_PERIOD_HOURS, 'hour', 'past'),
        (R_IN_PAST_PERIOD_MINS, 'minute', 'past'),
    ]
    res = []

    for regex, freq, before_or_after in regexes:
        multiplier = -1 if before_or_after == "past" else 1
        matches = re.finditer(regex, s)
        for match_obj in matches:
            group = match_obj.groups()

            date_parts: Dict[str, Any] = {
                'match': group,
                'match_text': match_obj.group(0),
                'match_start': match_obj.start(),
                'match_end': match_obj.end(),
                'date_parts': []
            }

            n_str = group[1]
            if n_str:
                n = word_to_num(n_str) if n_str != " " else 1

                if n == -1:
                    continue

                if freq == 'year':
                    res_dt = (now + relativedelta(years=multiplier * n))
                    y, m, d = res_dt.year, res_dt.month, res_dt.day
                    date_parts['date_parts'].extend([Year(y, fn), Month(m, fn), Day(d, fn),
                                                     OverrideTopWithNow(None, fn)])

                elif freq == 'month':
                    res_dt = now + relativedelta(months=multiplier * n)
                    y, m, d = res_dt.year, res_dt.month, res_dt.day
                    date_parts['date_parts'].extend([Year(y, fn), Month(m, fn), Day(d, fn),
                                                     OverrideTopWithNow(None, fn)])

                elif freq == 'week':
                    res_dt = (now + timedelta(days=multiplier * 7 * n))
                    y, m, d = res_dt.year, res_dt.month, res_dt.day
                    date_parts['date_parts'].extend([Year(y, fn), Month(m, fn), Day(d, fn),
                                                     OverrideTopWithNow(None, fn)])
                elif freq == 'day':
                    res_dt = (now + timedelta(days=multiplier * n))
                    y, m, d = res_dt.year, res_dt.month, res_dt.day
                    date_parts['date_parts'].extend([Year(y, fn), Month(m, fn), Day(d, fn),
                                                     OverrideTopWithNow(None, fn)])
                elif freq == 'hour':
                    res_dt = (now + timedelta(hours=multiplier * n))
                    y, m, d, h = res_dt.year, res_dt.month, res_dt.day, res_dt.hour
                    date_parts['date_parts'].extend([Year(y, fn), Month(m, fn), Day(d, fn), Hour(h, fn),
                                                     OverrideTopWithNow(None, fn)])
                elif freq == 'minute':
                    res_dt = (now + timedelta(minutes=multiplier * n))
                    y, mo, d, h, mi = res_dt.year, res_dt.month, res_dt.day, res_dt.hour, res_dt.minute
                    date_parts['date_parts'].extend([Year(y, fn), Month(mo, fn),
                                                     Day(d, fn), Hour(h, fn), Minute(mi, fn),
                                                     OverrideTopWithNow(None, fn)])

            res.append(date_parts)

    return res


def match_date_offset(s: str) -> List[Dict[str, Any]]:
    fn = 'date_offset'
    res = []

    # Check for weeks first
    weeks_matches = re.finditer(R_N_WEEKS, s)
    for match_obj in weeks_matches:
        # Use the captured group (match.group(1)), not the full match
        s_num = match_obj.group(1) if match_obj.groups() else match_obj.group(0)
        n = word_to_num(s_num)
        if n and n != -1:
            res.append({
                'match': s_num,
                'match_text': match_obj.group(0),
                'match_start': match_obj.start(),
                'match_end': match_obj.end(),
                'date_parts': [DayOffset(7 * n, fn)]
            })

    # Check for days if no weeks found
    if not res:
        days_matches = re.finditer(R_N_DAYS, s)
        for match_obj in days_matches:
            # Use the captured group (match.group(1)), not the full match
            s_num = match_obj.group(1) if match_obj.groups() else match_obj.group(0)
            n = word_to_num(s_num)
            if n and n != -1:
                res.append({
                    'match': s_num,
                    'match_text': match_obj.group(0),
                    'match_start': match_obj.start(),
                    'match_end': match_obj.end(),
                    'date_parts': [DayOffset(n, fn)]
                })

    return res


def match_day_of_month(s: str, now: datetime) -> List[Dict[str, Any]]:
    """
    Match standalone day of month expressions in Hungarian.
    This includes formats like "5-én", "elsején", "harmadikán", etc.
    :param s: The input string
    :param now: Current datetime for context
    :return: List of matching date parts
    """
    fn = 'day_of_month'
    res = []

    # Match numeric day with suffix: 1-én, 2-a, 3-át, 1-jén, 1-jei, 2-i, etc.
    numeric_matches = re.finditer(R_DAYNUM_SUFFIX, s)
    for match_obj in numeric_matches:
        match_groups = match_obj.groups()
        day_str, suffix = match_groups
        try:
            day_num = int(day_str)
            if 1 <= day_num <= 31:  # Valid day range
                res.append({
                    'match': day_str + '-' + suffix,
                    'match_text': match_obj.group(0),
                    'match_start': match_obj.start(),
                    'match_end': match_obj.end(),
                    'date_parts': [Day(day_num, fn)]
                })
        except ValueError:
            pass

    # Match day names: elseje, másodika, etc.
    day_name_matches = re.finditer(R_DAYNAME, s)
    for match_obj in day_name_matches:
        day_name = match_obj.group(0)
        day_num = word_to_num(day_name)
        if day_num != -1 and 1 <= day_num <= 31:
            res.append({
                'match': day_name,
                'match_text': match_obj.group(0),
                'match_start': match_obj.start(),
                'match_end': match_obj.end(),
                'date_parts': [Day(day_num, fn)]
            })

    return res


@return_on_value_error([])
def match_named_month_interval(s: str) -> List[Dict[str, Any]]:
    fn = "named_month_interval"
    matches = re.finditer(R_TOLIG_IMPLIED_END, s)

    months = ['jan', 'feb', 'mar', 'apr', 'maj', 'jun', 'jul', 'aug', 'szep', 'okt', 'nov', 'dec']

    res = []

    for match_obj in matches:
        group = match_obj.groups()

        group_res: Dict[str, Any] = {
            'match': group,
            'match_text': match_obj.group(0),
            'match_start': match_obj.start(),
            'match_end': match_obj.end(),
            'date_parts': []
        }

        month_extracted, from_day_extracted, till_day_extracted = group

        for i, month in enumerate(months):
            if month in remove_accent(month_extracted):
                group_res['date_parts'].append(Month(i + 1, fn))
                break

        from_day = word_to_num(from_day_extracted)
        till_day = word_to_num(till_day_extracted)

        if from_day and from_day != -1:
            group_res['date_parts'].append(StartDay(from_day, fn))

        if till_day and till_day != -1:
            group_res['date_parts'].append(EndDay(till_day, fn))

        # If something went wrong it's safest to discard everything
        if len(group_res["date_parts"]) == 3:
            res.append(group_res)

    return res


@return_on_value_error([])
def match_named_month_start_mid_end(
        s: str,
        now: datetime,
        search_scope: SearchScopes = SearchScopes.NOT_RESTRICTED
) -> List[Dict[str, Any]]:
    def has_month_already_pass(now, month):
        return month < now.month

    def get_last_day(y, m):
        _, last_day = calendar.monthrange(y, m)
        return last_day

    matches = re.finditer(R_NAMED_MONTH_SME, s)
    months = ['jan', 'feb', 'mar', 'apr', 'maj', 'jun', 'jul', 'aug', 'szep', 'okt', 'nov', 'dec']

    res = []

    for match_obj in matches:
        group = match_obj.groups()
        group = (group[0], group[1], group[2].lstrip('0')) if group[2] else (group[0], group[1], '')

        group_res: Dict[str, Any] = {
            'match': group,
            'match_text': match_obj.group(0),
            'match_start': match_obj.start(),
            'match_end': match_obj.end(),
            'date_parts': []
        }

        month_detected = None
        for i, month in enumerate(months):
            if month in remove_accent(group[1]):
                group_res['date_parts'].append(Month(i + 1, 'named_month_sme'))
                month_detected = i + 1
                break

        missing_month_end = False
        if bool(group[2] and group[2].strip(" ")) and month_detected is not None:
            if "elej" in remove_accent(group[2]):
                group_res['date_parts'].extend([StartDay(1, 'named_month_sme'), EndDay(10, 'named_month_sme')])
            elif "kozep" in remove_accent(group[2]):
                group_res['date_parts'].extend([StartDay(10, 'named_month_sme'), EndDay(20, 'named_month_sme')])
            elif "veg" in remove_accent(group[2]):
                group_res['date_parts'].extend([StartDay(20, 'named_month_sme')])
                missing_month_end = True  # can't calculate last day of the month without knowing the year+month

        detected_date_assumed_horizont = None
        if month_detected is not None:
            if now.month == month_detected:
                detected_date_assumed_horizont = "current"
            elif has_month_already_pass(now, month_detected):
                detected_date_assumed_horizont = "past"
            else:
                detected_date_assumed_horizont = "future"

        if month_detected is None:
            continue

        year_detected = now.year
        if bool(group[0] and group[0].strip(" ")):
            year_detected_ = word_to_num(group[0])
            if year_detected_ != -1:
                group_res['date_parts'].append(Year(year_detected_, 'named_month_sme'))
                year_detected = year_detected_
            else:
                if ('jovo' in remove_accent(group[0])
                        # hack
                        and 'jovok' not in remove_accent(group[0])):
                    group_res['date_parts'].append(Year(now.year + 1, 'named_month_sme'))
                    year_detected = now.year + 1
                elif 'tavaly' in remove_accent(group[0]):
                    group_res['date_parts'].append(Year(now.year - 1, 'named_month_sme'))
                    year_detected = now.year - 1
        else:
            if search_scope == SearchScopes.FUTURE_DAY and detected_date_assumed_horizont == "past":
                group_res['date_parts'].append(Year(now.year + 1, 'named_month_sme'))
                year_detected = now.year + 1
            elif search_scope == SearchScopes.PAST_SEARCH and detected_date_assumed_horizont == "future":
                group_res['date_parts'].append(Year(now.year - 1, 'named_month_sme'))
                year_detected = now.year - 1

        if missing_month_end:
            last_day = get_last_day(year_detected, month_detected)
            group_res['date_parts'].append(EndDay(last_day, 'named_month_sme'))

        # Trim whitespace from match text and adjust span positions
        full_text: str = str(group_res['match_text'])
        trimmed_text = full_text.strip()
        if trimmed_text != full_text:
            trimmed_start = int(group_res['match_start']) + len(full_text) - len(full_text.lstrip())
            trimmed_end = int(group_res['match_end']) - len(full_text) + len(full_text.rstrip())
            group_res['match_text'] = trimmed_text
            group_res['match_start'] = trimmed_start
            group_res['match_end'] = trimmed_end

        res.append(group_res)

    return res
