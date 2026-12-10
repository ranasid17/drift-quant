import unittest
from drift_data.normalization.sessions import sessions_from_calendar
from drift_data.schemas import ContractError

CAL = {'calendar':'XNYS','exchange_calendars':'test','sessions':[
 {'date':'2024-11-27','open':'2024-11-27T14:30:00+00:00','close':'2024-11-27T21:00:00+00:00'},
 {'date':'2024-11-29','open':'2024-11-29T14:30:00+00:00','close':'2024-11-29T18:00:00+00:00'},
 {'date':'2024-12-02','open':'2024-12-02T14:30:00+00:00','close':'2024-12-02T21:00:00+00:00'}]}

class SessionsTests(unittest.TestCase):
 def test_early_close_and_neighbors_across_holiday_weekend(self):
  rows=sessions_from_calendar(CAL,'2024-11-29','2024-11-29','0'*64)
  self.assertEqual(len(rows),1)
  self.assertTrue(rows[0]['early_close'])
  self.assertEqual(rows[0]['previous_session'],'2024-11-27')
  self.assertEqual(rows[0]['next_session'],'2024-12-02')
  self.assertEqual(rows[0]['close_utc'],'2024-11-29T18:00:00.000000Z')
 def test_bad_order_and_bad_hours_rejected(self):
  for sessions in [list(reversed(CAL['sessions'])), [dict(CAL['sessions'][0],close='2024-11-27T14:00:00+00:00')]]:
   with self.assertRaises(ContractError):
    sessions_from_calendar(dict(CAL,sessions=sessions),'2024-11-01','2024-12-31','0'*64)
