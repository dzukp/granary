from pylogic.tagsrv.module_dispatcher import SerialDispatcher
from pylogic.tagsrv.owen_m110 import (
    OwenM110DiModule,
    OwenM110DoModule,
    OwenM110AiModule,
)
from pylogic.tagsrv.tagsrv import InTag, OutTag
from pylogic.tagsrv.serialsource import SerialSource
import settings

tags = {
    'in': {},
    'out': {},
}
modules = []


serial_source = SerialSource(
    port=settings.COMPORT,
    baudrate=settings.BAUDRATE,
)


for i in range(1, 20):
    module_tags = [InTag(j) for j in range(1, 9)]
    modules.append(
        OwenM110DiModule(
            # ip='127.0.0.1',
            # port=5020,
            serial=serial_source.serial,
            slave=i,
            timeout=0.1,
            tags=module_tags,
            name=f'DI_{i:02}',
        ),
    )
    tags['in'].update({f'di_{i}_{tag.addr}': tag for tag in module_tags})


# А33/А34 — дискретные датчики аварий норий и скребковых конвейеров (по 32 входа)
for i in (33, 34):
    module_tags = [InTag(j) for j in range(1, 33)]
    modules.append(
        OwenM110DiModule(
            serial=serial_source.serial,
            slave=i,
            timeout=0.1,
            tags=module_tags,
            name=f'DI_{i:02}',
        ),
    )
    tags['in'].update({f'di_{i}_{tag.addr}': tag for tag in module_tags})


for i in range(21, 31):
    module_tags = [OutTag(j) for j in range(1, 9)]
    modules.append(
        OwenM110DoModule(
            # ip='127.0.0.1',
            # port=5020,
            serial=serial_source.serial,
            slave=i,
            timeout=0.1,
            tags=module_tags,
            name=f'DO_{i:02}',
        ),
    )
    tags['out'].update({f'do_{i}_{tag.addr}': tag for tag in module_tags})

# А35 — DO модуль (ШСД), аспирация №2/№3
module_tags = [OutTag(j) for j in range(1, 9)]
modules.append(
    OwenM110DoModule(
        serial=serial_source.serial,
        slave=35,
        timeout=0.1,
        tags=module_tags,
        name='DO_35',
    ),
)
tags['out'].update({f'do_35_{tag.addr}': tag for tag in module_tags})

for i in (31, 32):
    module_tags = [InTag(j) for j in range(1, 9)]
    modules.append(
        OwenM110AiModule(
            serial=serial_source.serial,
            slave=i,
            timeout=0.1,
            tags=module_tags,
            name=f'AI_{i:02}',
        )
    )
    tags['in'].update({f'ai_{i}_{tag.addr}': tag for tag in module_tags})


tagsrv_config = {
    'tags': tags,
    'dispatchers': {'main': SerialDispatcher(modules=modules)},
}
