from mechanism import MechManager
from pylogic.channel import InChannel
from pylogic.io_object import IoObject
from pylogic.modbus_supervisor import ModbusDataObject


class FeedMill(IoObject, MechManager, ModbusDataObject):
    def __init__(self, name, parent):
        super().__init__(name, parent)
        self.mb_cells_idx = None
        self.human_name = ''
        self.di_silo_1_full = InChannel(False)
        self.di_silo_2_full = InChannel(False)
        self.di_silo_3_full = InChannel(False)

    def mb_output(self, start_addr):
        if self.mb_cells_idx is not None:
            status = (
                int(self.di_silo_1_full.val) * (1 << 0)
                + int(self.di_silo_2_full.val) * (1 << 1)
                + int(self.di_silo_3_full.val) * (1 << 2)
            )
            return {
                self.mb_cells_idx: 0,
                self.mb_cells_idx + 1: status,
            }
        else:
            return {}
