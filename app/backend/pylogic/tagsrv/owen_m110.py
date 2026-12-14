from time import time

import modbus_tk
import modbus_tk.defines as cst
from modbus_tk import modbus_rtu

import struct

from pylogic.tagsrv.owen_mx210 import BaseOwenMx210
from pylogic.tagsrv.tagsrv_logger import logger


class BaseM110Module(BaseOwenMx210):
    def __init__(self, tags, serial=None, *args, **kwargs):
        self.serial_port = serial
        super().__init__(tags, *args, **kwargs)
        self.logger = logger.getChild(self.name)

    def init(self):
        if self.serial_port:
            self.mb = modbus_rtu.RtuMaster(serial=self.serial_port)
            self.mb.set_timeout(max(0.01, self.timeout))
        else:
            super().init()

    def process(self):
        try:
            self.do_request()
        except modbus_tk.modbus.ModbusError:
            self.ok = False
            self.logger.error('ModbusError')
        except TimeoutError:
            self.ok = False
            self.logger.error('socket.timeout')
            self.init()
        except Exception:
            self.ok = False
            self.logger.exception('Unexpected exception')
        else:
            self.ok = True
            self.last_ok = time()

    def do_request(self):
        raise NotImplementedError


class OwenM110DiModule(BaseM110Module):
    """Дискретный ввод"""

    STARTING_ADDRESS = 51

    def __init__(self, tags, serial, ip='', port=502, slave=1, timeout=0.05, **kwargs):
        self.name = kwargs.get('name') or self.name
        super().__init__(tags, serial, ip, port, slave, timeout, **kwargs)
        sorted_tags = sorted(tags, key=lambda x: x.addr)
        self.quantity = 2 if sorted_tags[-1].addr - sorted_tags[0].addr > 16 else 1
        self.data_format = (
            '>I' if sorted_tags[-1].addr - sorted_tags[0].addr > 16 else '>H'
        )

    def do_request(self):
        res = self.mb.execute(
            slave=self.slave,
            function_code=cst.READ_HOLDING_REGISTERS,
            starting_address=self.STARTING_ADDRESS,
            quantity_of_x=self.quantity,
            data_format=self.data_format,
        )[0]
        if self.quantity == 2:
            res = ((res & 0x0000FFFF) << 16) + ((res & 0xFFFF0000) >> 16)
        self.logger.debug(
            f'data readed {bin(res)[2:].zfill(16 * self.quantity)}',
        )
        for tag in self.tags:
            tag.value = (res & (1 << (tag.addr - 1))) != 0

    def _value_to_str(self, value):
        return str(int(value)) if value is not None else '-'


class OwenM110DiModule32(OwenM110DiModule):
    STARTING_ADDRESS = 99


class OwenM110AiModule(BaseM110Module):
    """Аналоговый ввод МВ110 (8 входов)"""

    def __init__(self, tags, serial, ip='', port=502, slave=1, timeout=0.05, **kwargs):
        self.name = kwargs.get('name') or self.name
        super().__init__(tags, serial, ip, port, slave, timeout, **kwargs)

    def do_request(self):
        res = self.mb.execute(
            slave=self.slave,
            function_code=cst.READ_HOLDING_REGISTERS,
            starting_address=0,
            quantity_of_x=48,
            data_format='>' + 'H' * 48,
        )
        self.logger.debug(f'data readed {[x for x in res]}')
        f_data = [
            struct.unpack('>f', struct.pack('>HH', res[i * 6 + 4], res[i * 6 + 5]))[0]
            for i in range(0, 8)
        ]
        statuses = [res[i * 6 + 2] for i in range(0, 8)]
        for tag in self.tags:
            status = statuses[tag.addr - 1]
            if status:
                self.logger.warning(
                    f'input {tag.addr} status {status:#06x}, value is not valid',
                )
            value = f_data[tag.addr - 1]
            tag.value = tag.filter.apply(value) if tag.filter else value
        self.logger.debug(f'values readed {[tag.value for tag in self.tags]}')

    def _value_to_str(self, value):
        return f'{value:.3f}' if value is not None else '-'


class OwenM110DoModule(BaseM110Module):
    """Дискретный вывод"""

    def __init__(self, tags, serial, ip='', port=502, slave=1, timeout=0.05, **kwargs):
        self.name = kwargs.get('name') or self.name
        super().__init__(
            tags=tags,
            serial=serial,
            ip=ip,
            port=port,
            slave=slave,
            timeout=timeout,
            **kwargs,
        )

    def do_request(self):
        data = 0
        for tag in self.tags:
            value = bool(tag.value)
            data |= int(value) << (tag.addr - 1)
        self.mb.execute(
            slave=self.slave,
            function_code=cst.WRITE_MULTIPLE_REGISTERS,
            starting_address=50,
            quantity_of_x=1,
            output_value=(data,),
            data_format='>H',
        )
        self.logger.debug(
            f'Write data request ok. data = {bin(data)[2:].zfill(16)}',
        )

    def _value_to_str(self, value):
        return str(int(value)) if value is not None else '-'
