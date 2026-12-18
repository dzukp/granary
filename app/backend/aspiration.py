from mechanism import Mechanism, MechManager
from pylogic.io_object import IoObject
from pylogic.modbus_supervisor import ModbusDataObject


class Aspiration(IoObject, MechManager, ModbusDataObject):
    _save_attrs = ('aspiration_enabled',)

    def __init__(self, name, parent):
        super().__init__(name, parent)
        self.mb_cells_idx = None
        self.human_name = ''
        self.aspiration_enabled = False

    def is_running(self):
        mechanisms = [child for child in self.children if isinstance(child, Mechanism)]
        return bool(mechanisms) and all(mech.is_running() for mech in mechanisms)

    def mb_input(self, start_addr, data):
        if self.mb_cells_idx is not None:
            pass

    def mb_output(self, start_addr):
        if self.mb_cells_idx is not None:
            status = 0
            return {
                self.mb_cells_idx - start_addr + 0: 2222,
                self.mb_cells_idx - start_addr + 1: status,
            }
        return {}
