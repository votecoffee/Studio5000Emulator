"""Explicit, source-checked identities for local protocol compatibility tests."""
from dataclasses import dataclass
import struct
from .model import ModelError

PROFILES=('research','logix-v35-l85e')
VIRTUAL_CONTROLLER_SERIAL = 0x4C4C0001
# ControlLogix 5580 product codes in the v35 ControllerDevice help.
CONTROLLOGIX_5580_PRODUCT_CODES = {
    '1756-L81E': 164, '1756-L82E': 165, '1756-L83E': 166,
    '1756-L84E': 167, '1756-L85E': 168,
}


def controller_status_word(mode):
    """Encode the emulator status for a fixed Remote keyswitch."""
    return 0x3000 | {'Run': 0x60, 'Program': 0x70, 'Faulted': 0x450}[mode]


def identity_class_attributes():
    return {number: struct.pack('<H', value)
            for number, value in ((1, 1), (2, 1), (3, 1), (6, 7), (7, 102))}


@dataclass(frozen=True)
class Identity:
    profile:str
    vendor:int
    device_type:int
    product_code:int
    major:int
    minor:int
    product_name:str
    serial:int=VIRTUAL_CONTROLLER_SERIAL
    hardware_revision:tuple[int,int]=(1,0)
    firmware_build:int=0

    @classmethod
    def from_project(cls,profile,project):
        if profile not in PROFILES:raise ModelError('Unknown protocol identity profile')
        if profile=='research':return cls(profile,0xFFFF,0x0E,1,35,1,'LogixLab v35 research target')
        if project.processor!='1756-L85E' or project.version!='35':
            raise ModelError('The experimental L85E profile requires a 1756-L85E v35 project')
        try:minor=int(project.minor_version)
        except (ValueError,TypeError):raise ModelError('Controller minor revision is unknown')
        if not 1<=minor<=255:raise ModelError('Controller minor revision must be 1..255 for the identity profile')
        return cls(profile,1,0x0E,CONTROLLOGIX_5580_PRODUCT_CODES[project.processor],35,minor,'1756-L85E/B')

    def attributes(self, *, status_word=0):
        name=self.product_name.encode('ascii')
        return {1:struct.pack('<H',self.vendor),2:struct.pack('<H',self.device_type),
                3:struct.pack('<H',self.product_code),4:bytes((self.major,self.minor)),
                5:struct.pack('<H',status_word),6:struct.pack('<I',self.serial),7:bytes((len(name),))+name,8:b'\x03',
                # Explicit virtual-device values; never copied from a physical
                # controller or inferred from an offline project's minor rev.
                101:bytes(self.hardware_revision),102:struct.pack('<I',self.firmware_build)}

    def all_attributes(self, *, status_word=0):
        attributes = self.attributes(status_word=status_word)
        return b''.join(attributes[number] for number in range(1,8))

    def description(self):
        return {'profile':self.profile,'vendor':self.vendor,'device_type':self.device_type,'product_code':self.product_code,
                'revision':{'major':self.major,'minor':self.minor},'product_name':self.product_name,
                'hardware_revision':{'major':self.hardware_revision[0],'minor':self.hardware_revision[1]},
                'firmware_build':self.firmware_build,
                'revision_metadata_policy':f'Virtual hardware {self.hardware_revision[0]}.{self.hardware_revision[1]} and profile firmware build {self.firmware_build}; not physical-controller provenance',
                'serial':f'{self.serial:08X}','experimental':True,'native_controller_equivalence':'UNVERIFIED'}
