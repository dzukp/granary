from db_logger import db_logger
from pylogic.io_object import IoObject


class DBLoggerMixin:
    def info(self, txt):
        prefix = f'{self.human_name}: ' if self.human_name else ''
        db_logger.info(f'{prefix}{txt}')

    def warning(self, txt):
        prefix = f'{self.human_name}: ' if self.human_name else ''
        db_logger.warning(f'{prefix}{txt}')

    def error(self, txt):
        prefix = f'{self.human_name}: ' if self.human_name else ''
        db_logger.error(f'{prefix}{txt}')


class Mechanism(IoObject, DBLoggerMixin):
    def __init__(self, name, parent):
        super().__init__(name, parent)
        self.next_mechanisms: list[Mechanism] = []

    def init(self):
        if not self.next_mechanisms:
            return
        next_mech_names = self.next_mechanisms
        self.next_mechanisms = []
        root = self.parent
        while root.parent is not None:
            root = root.parent
        for next_mech in next_mech_names:
            found = next(
                (obj for obj in root.get_all_objects() if obj.name == next_mech),
                None,
            )
            if found is not None:
                self.next_mechanisms.append(found)
            else:
                self.logger.error(
                    f'{self.name}: next mechanism `{next_mech}` not found',
                )

    def is_running(self):
        raise NotImplementedError

    def is_fault(self):
        return False

    def check_next_mechanisms(self):
        if not self.next_mechanisms:
            return True
        for mech in self.next_mechanisms:
            if mech.is_running():
                return True
        return False

    def disable(self):
        raise NotImplementedError

    def enable(self):
        raise NotImplementedError


class MechManager(DBLoggerMixin):
    def disable(self):
        for child in self.children:
            if isinstance(child, Mechanism):
                child.disable()

    def enable(self):
        for child in self.children:
            if isinstance(child, Mechanism):
                child.enable()

    def is_running(self):
        return any(mech.is_running() for mech in self.children)
