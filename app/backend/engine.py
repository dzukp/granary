from exceptions import LogicException
from mechanism import Mechanism
from pylogic.channel import InChannel, OutChannel
from pylogic.modbus_supervisor import ModbusDataObject
from pylogic.timer import Ton


class Engine(Mechanism, ModbusDataObject):
    # Состояния привода
    STOPPED = 0
    STARTING = 1
    RUNNING = 2
    STOPPING = 3
    FAULT = 4
    NOT_READY = 5

    # Причины аварий базового привода
    FAULT_NONE = 0
    FAULT_START_TIMEOUT = 1
    FAULT_STOP_TIMEOUT = 2
    FAULT_RUNNING_LOST = 3
    FAULT_EMERGENCY_STOP = 4

    FAULT_TEXTS = {
        FAULT_START_TIMEOUT: 'Авария запуска',
        FAULT_STOP_TIMEOUT: 'Авария остановки',
        FAULT_RUNNING_LOST: 'Авария работы',
        FAULT_EMERGENCY_STOP: 'Аварийный стоп',
    }

    _save_attrs = ('timeout', 'disabled_di')

    def __init__(self, name, parent):
        super().__init__(name, parent)
        self.do_start = OutChannel(False)
        self.di_started = InChannel(False)
        self.di_ready = InChannel(True)
        self.disabled_di = False
        self.human_name = ''
        self.enabled = True
        self.state = self.STOPPED
        self.ton = Ton()
        self.timeout = 5.0
        self.mb_cells_idx = None
        self.fault_cause = self.FAULT_NONE

    def process(self):
        # Если нет сигнала готовности и DI не игнорируются - переходим в NOT_READY
        if not self.disabled_di and not self.di_ready.val:
            if self.state in (self.RUNNING,):
                self._set_fault(self.FAULT_EMERGENCY_STOP)
            elif self.state not in (self.FAULT, self.NOT_READY):
                self._set_state(self.NOT_READY)
                self.logger.warning(f'{self.name}: not ready')
                self.error('не готов')

        elif self.state == self.NOT_READY:
            # Готовность восстановилась - возвращаемся в STOPPED
            self._set_state(self.STOPPED)
            self.logger.info(f'{self.name}: ready, state -> STOPPED')
            self.info('готов')

        if self.state == self.STOPPED:
            self.do_start.val = False
            self.ton.process(False, self.timeout)

        elif self.state == self.STARTING:
            self.do_start.val = True
            if not self.check_next_mechanisms():
                self._set_state(self.STOPPING)
                self.logger.warning(
                    f'{self.name}: next mechanism not running -> STOPPING',
                )
            else:
                started = self.di_started.val if not self.disabled_di else True
                if self.ton.process(not started, self.timeout):
                    # Таймаут истёк, а привод не запустился - авария
                    if not started:
                        self._set_fault(self.FAULT_START_TIMEOUT)
                elif started:
                    self._set_state(self.RUNNING)
                    self.logger.info(f'{self.name}: running')
                    self.info('запущен')

        elif self.state == self.RUNNING:
            self._process_running()

        elif self.state == self.STOPPING:
            self.do_start.val = False
            started = self.di_started.val if not self.disabled_di else False
            if self.ton.process(started, self.timeout):
                # Таймаут истёк, а привод не остановился - авария
                if started:
                    self._set_fault(self.FAULT_STOP_TIMEOUT)
            elif not started:
                self._set_state(self.STOPPED)
                self.logger.info(f'{self.name}: stopped')
                self.info('остановлен')

        elif self.state == self.FAULT:
            self.do_start.val = False
            self.ton.process(False, self.timeout)

        elif self.state == self.NOT_READY:
            self.do_start.val = False
            self.ton.process(False, self.timeout)

        else:
            raise LogicException(f'{self.name}: invalid state: {self.state}')

    def _process_running(self):
        self.do_start.val = True
        self.ton.process(False, self.timeout)
        # Пропадание di_started во время работы - авария
        if not self.disabled_di and not self.di_started.val:
            self._set_fault(self.FAULT_RUNNING_LOST)
        elif not self.check_next_mechanisms():
            self._set_state(self.STOPPING)
            self.logger.warning(
                f'{self.name}: next mechanism not running -> STOPPING',
            )

    def is_running(self):
        return self.state in (self.STARTING, self.RUNNING)

    def is_fault(self):
        return self.state == self.FAULT

    def enable(self):
        if not self.enabled:
            self.enabled = True
            self.logger.info(f'{self.name}: enabled')

    def disable(self):
        if self.enabled:
            self.enabled = False
            self._set_state(self.STOPPING)
            self.logger.info(f'{self.name}: disabled -> STOPPING')

    def start(self):
        if not self.enabled:
            self.logger.warning(f'{self.name}: start ignored - disabled')
            return
        if self.state == self.FAULT:
            self.logger.warning(f'{self.name}: start command ignored - FAULT')
            return
        if not self.disabled_di and not self.di_ready.val:
            self.logger.warning(
                f'{self.name}: start command ignored - NOT_READY',
            )
            return
        if self.state != self.STARTING:
            self._set_state(self.STARTING)
            self.logger.info(f'{self.name}: start command')
            self.info('команда "Пуск"')

    def stop(self):
        if self.state == self.FAULT:
            self.logger.warning(f'{self.name}: stop command ignored - FAULT')
            return
        if self.state != self.STOPPING:
            self._set_state(self.STOPPING)
            self.logger.info(f'{self.name}: stop command')
            self.info('команда "Стоп"')

    def reset(self):
        if self.state == self.FAULT:
            self.fault_cause = self.FAULT_NONE
            self._set_state(self.STOPPED)
            self.logger.info(f'{self.name}: reset -> STOPPED')
            self.info('команда "Сброс аварии"')

    def disable_di(self):
        if not self.disabled_di:
            self.disabled_di = True
            self.save()
            self.logger.info(f'{self.name}: disable DI')
            self.info('команда "Маскирование датчиков"')

    def enable_di(self):
        if self.disabled_di:
            self.disabled_di = False
            self.save()
            self.logger.info(f'{self.name}: enable DI')
            self.info('команда "Отключение маскирования датчиков"')

    def set_timeout(self, timeout_sec: int):
        if self.timeout != timeout_sec:
            self.timeout = timeout_sec
            self.save()
            self.logger.info(f'{self.name}: timeout set to {timeout_sec} s')

    def _set_fault(self, cause: int):
        self.fault_cause = cause
        self._set_state(self.FAULT)
        text = self.FAULT_TEXTS.get(cause, 'авария')
        self.logger.error(f'{self.name}: {text} -> FAULT')
        self.error(text)

    def _set_state(self, state: int):
        if self.state != state:
            self.state = state
            self.ton.reset()

    def mb_input(self, start_addr, data):
        if self.mb_cells_idx is not None:
            zero_addr = self.mb_cells_idx - start_addr
            cmd = data[zero_addr]
            if cmd & 0x0001:
                self.start()
            if cmd & 0x0002:
                self.stop()
            if cmd & 0x0004:
                self.disable_di()
            if cmd & 0x0008:
                self.enable_di()
            if cmd & 0x0010:
                self.reset()
            if cmd & 0x0020:
                self.enable()
            if cmd & 0x0040:
                self.disable()
            self.set_timeout(data[zero_addr + 1])

    def mb_output(self, start_addr):
        if self.mb_cells_idx is not None:
            status = (
                int(self.di_started.val) * (1 << 0)
                + int(self.di_ready.val) * (1 << 2)
                + int(self.do_start.val) * (1 << 3)
                + int(self.disabled_di) * (1 << 5)
                + int(self.enabled) * (1 << 6)
                + int(self.state == self.RUNNING) * (1 << 7)
            )
            return {
                self.mb_cells_idx + 0: 0,
                self.mb_cells_idx + 1: int(self.timeout),
                self.mb_cells_idx + 2: status,
                self.mb_cells_idx + 3: self.state,
                self.mb_cells_idx + 6: self.fault_cause,
            }
        else:
            return {}


class OverflowEngine(Engine):
    """Привод с контролем переполнения бункеров.

    Для каждого из трёх датчиков переполнения можно назначить останов
    конвейера. Назначенные датчики хранятся в битовой маске overflow_mask
    (бит 0 - датчик 1, бит 1 - датчик 2, бит 2 - датчик 3).
    """

    _save_attrs = Engine._save_attrs + ('overflow_mask',)

    # Биты команды: назначить / снять датчик
    CMD_SET_BITS = (7, 9, 11)
    CMD_CLEAR_BITS = (8, 10, 12)
    # Биты статуса: датчик назначен для останова
    STATUS_BITS = (9, 10, 11)

    def __init__(self, name, parent):
        super().__init__(name, parent)
        self.di_silo_1_full = InChannel(False)
        self.di_silo_2_full = InChannel(False)
        self.di_silo_3_full = InChannel(False)
        self.overflow_mask = 0

    def _overflow_sensors(self):
        return (self.di_silo_1_full, self.di_silo_2_full, self.di_silo_3_full)

    def _check_overflow(self):
        if not self.overflow_mask:
            return False
        for idx, sensor in enumerate(self._overflow_sensors()):
            if self.overflow_mask & (1 << idx) and sensor.val:
                return True
        return False

    def process(self):
        if self.state in (self.STARTING, self.RUNNING) and self._check_overflow():
            self._set_state(self.STOPPING)
            self.logger.warning(
                f'{self.name}: silo full -> STOPPING (mask={self.overflow_mask})',
            )
            self.warning('бункер заполнен -> останов')
        super().process()

    def mb_input(self, start_addr, data):
        super().mb_input(start_addr, data)
        if self.mb_cells_idx is None:
            return
        zero_addr = self.mb_cells_idx - start_addr
        cmd = data[zero_addr]
        mask = self.overflow_mask
        for idx in range(3):
            if cmd & (1 << self.CMD_SET_BITS[idx]):
                mask |= 1 << idx
            if cmd & (1 << self.CMD_CLEAR_BITS[idx]):
                mask &= ~(1 << idx)
        if mask != self.overflow_mask:
            self.overflow_mask = mask
            self.save()
            self.logger.info(
                f'{self.name}: overflow mask set to 0b{mask:03b}',
            )

    def mb_output(self, start_addr):
        result = super().mb_output(start_addr)
        if self.mb_cells_idx is not None:
            status_key = self.mb_cells_idx + 2
            status = result[status_key]
            for idx in range(3):
                if self.overflow_mask & (1 << idx):
                    status |= 1 << self.STATUS_BITS[idx]
            result[status_key] = status
        return result


class SensoredEngine(Engine):
    """Привод с датчиком тока и дискретными датчиками аварий
    (подпор, контроль скорости, сход ленты вверху/внизу).

    Используется для норий и скребковых конвейеров. Каналы датчиков
    опциональны: проверяются только если привязаны (имя задано в конфиге).
    """

    # Причины аварий по дополнительным датчикам
    FAULT_PODPOR = 5
    FAULT_SPEED = 6
    FAULT_BELT_TOP = 7
    FAULT_BELT_BOTTOM = 8

    FAULT_TEXTS = {
        **Engine.FAULT_TEXTS,
        FAULT_PODPOR: 'Подпор',
        FAULT_SPEED: 'РДКС',
        FAULT_BELT_TOP: 'Сход верх',
        FAULT_BELT_BOTTOM: 'Сход низ',
    }

    # Задержка перед аварией «работа» при пропадании di_started.
    # Даём время остальным сигналам (они могут припоздать) - do_start не снимаем.
    LOST_DI_DELAY = 0.5

    _save_attrs = Engine._save_attrs + ('warning_current_limit',)

    def __init__(self, name, parent):
        super().__init__(name, parent)
        self.ai_current = InChannel(0.0)
        self.warning_current_limit = 10
        self.hi_current = False
        self.di_podpor = InChannel(False)
        self.di_speed = InChannel(False)
        self.di_belt_top = InChannel(False)
        self.di_belt_bottom = InChannel(False)
        self.di_lost_ton = Ton()

    def process(self):
        self._check_current()
        super().process()

    def _process_running(self):
        self.do_start.val = True
        self.ton.process(False, self.timeout)
        cause = self._check_sensors()
        if cause is not None:
            self._set_fault(cause)
        elif not self.disabled_di and not self.di_started.val:
            # di_started пропал: ждём LOST_DI_DELAY, не снимая do_start,
            # чтобы успели прийти остальные сигналы
            if self.di_lost_ton.process(True, self.LOST_DI_DELAY):
                self._set_fault(self.FAULT_RUNNING_LOST)
        else:
            self.di_lost_ton.reset()
            if not self.check_next_mechanisms():
                self._set_state(self.STOPPING)
                self.logger.warning(
                    f'{self.name}: next mechanism not running -> STOPPING',
                )

    def _check_sensors(self):
        if self.disabled_di:
            return None
        if self.di_podpor.name and self.di_podpor.val:
            return self.FAULT_PODPOR
        if self.di_speed.name and self.di_speed.val:
            return self.FAULT_SPEED
        if self.di_belt_top.name and self.di_belt_top.val:
            return self.FAULT_BELT_TOP
        if self.di_belt_bottom.name and self.di_belt_bottom.val:
            return self.FAULT_BELT_BOTTOM
        return None

    def _check_current(self):
        if not self.ai_current.name:
            return
        if self.ai_current.val > self.warning_current_limit and not self.hi_current:
            self.hi_current = True
            self.logger.warning(
                f'{self.name}: high current {self.ai_current.val:.1f} > {self.warning_current_limit}'
            )
            self.warning(f'превышен лимит по току {self.ai_current.val:.1f}А')
        elif self.ai_current.val <= self.warning_current_limit and self.hi_current:
            self.hi_current = False
            self.logger.info(f'{self.name}: normal current')
            self.info('ток в норме')

    def set_warning_current_limit(self, limit: int):
        if self.warning_current_limit != limit:
            self.warning_current_limit = limit
            self.save()
            self.logger.info(f'{self.name}: warning limit set to {limit}')

    def mb_input(self, start_addr, data):
        super().mb_input(start_addr, data)
        if self.mb_cells_idx is not None:
            zero_addr = self.mb_cells_idx - start_addr
            self.set_warning_current_limit(data[zero_addr + 5])

    def mb_output(self, start_addr):
        out = super().mb_output(start_addr)
        if self.mb_cells_idx is not None:
            out[self.mb_cells_idx + 2] |= int(self.hi_current) * (1 << 8)
            out[self.mb_cells_idx + 4] = self.ai_current.val * 10
            out[self.mb_cells_idx + 5] = int(self.warning_current_limit)
        return out
