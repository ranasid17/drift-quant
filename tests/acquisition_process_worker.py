"""Synthetic process exit between raw publication and acquisition-state commit."""
import os
import sys
from unittest.mock import patch
from drift_data.config import load_config
from drift_data.acquisition.fetch import fetch
from drift_data.provider.auth import Credential
from test_acquisition import Provider,ASOF
from test_transport import FakeTime,SECRET
from drift_data.provider.probe_calendar import freeze
clock=FakeTime()
with patch("drift_data.acquisition.fetch._record_success",side_effect=lambda *args:os._exit(27)):
    fetch(load_config(sys.argv[1]),plan_id=sys.argv[2],online=True,credential=Credential(SECRET),
          adapter=Provider(freeze(ASOF)),clock=clock.clock,sleep=clock.sleep)
