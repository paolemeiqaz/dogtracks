"""冒烟测试：真正启动 Kivy App，走一遍撒尿/圈地/决斗/改名/存档。

    python tools/smoke.py
"""

import os
import sys
import tempfile
import time

os.environ.setdefault("KIVY_NO_ARGS", "1")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
DATA = tempfile.mkdtemp(prefix="dogtracks-smoke-")
os.environ["DOGTRACKS_DATA"] = DATA

from kivy.config import Config

Config.set("graphics", "width", "412")
Config.set("graphics", "height", "892")
Config.set("graphics", "resizable", "0")
Config.set("graphics", "multisamples", "0")

from kivy.clock import Clock

from dogtracks.geometry import destination
from dogtracks.ui.mainapp import DogTracksApp


class SmokeApp(DogTracksApp):
    def on_start(self):
        super().on_start()
        Clock.schedule_once(self.run_checks, 1.5)

    def run_checks(self, _dt):
        try:
            service = self.service
            assert service.profile is not None
            print("PROFILE", service.profile.name, service.profile.color_id)
            print("URINE", service.my_urine())

            # 撒尿
            before = service.my_urine()
            service.pee()
            assert service.my_urine() == before - 1
            print("PEE_OK", len(service.territories))

            # 圈地
            center = service.current_center()
            polygon = [destination(center, i * 30.0, 40.0) for i in range(12)]
            service.add_loop(polygon)
            print("LOOP_OK", len(service.territories), "level", service.my_level)

            # 决斗
            dog = service.nearby_dogs()[0]
            plan, record = service.duel_with(dog)
            print("DUEL_OK", record.winner, plan.my_rate, plan.their_rate,
                  "coins", service.profile.coins)

            # 设置
            service.rename("冒烟测试汪")
            service.set_color("purple")
            service.save()

            state_path = os.path.join(DATA, "state.json")
            assert os.path.exists(state_path), "存档文件没有写出来"
            print("SAVE_OK", os.path.getsize(state_path))
            print("SMOKE_OK")
        except Exception:
            import traceback

            traceback.print_exc()
        finally:
            Clock.schedule_once(lambda _dt: self.stop(), 0.2)


SmokeApp().run()
