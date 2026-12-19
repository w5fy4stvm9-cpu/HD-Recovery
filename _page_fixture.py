"""The phone the details-page screenshots are drawn from. No device, no network."""
"""Render the details page itself (data-view="devicefull") from a fixture, for the report.

The values are the ones Hamedo's own phone reported: iPhone 12 / iPhone13,2, sold as VC/A and
set to en_EG, 132 cycles at the entry's top level and 125 in the pack, a capacity ratio of 91%
beside the phone's own 100%. The entry rows carry the entry and key a real read would name.
Nothing here touches a device.
"""
import details
import i18n

FIELDS = {
    'name': 'iPhone', 'product': 'iPhone13,2', 'version': '27.2', 'build': '24B119',
    'serial': 'DNPDD2620F00', 'ecid': '8255219204468000', 'model_number': 'MGHN3',
    'region': 'VC/A', 'locale': 'en_EG', 'timezone': 'Africa/Cairo',
    'wifi': 'FC:66:CF:18:66:B7', 'bluetooth': 'FC:66:CF:10:AD:63',
    'imei': '353045111597868', 'imei2': '353045112130651', 'baseband': '8.10.01',
    'baseband_status': 'BBInfoAvailable', 'baseband_serial': 'ee16f6c9',
    'activation': 'Activated', 'sim1': 'physical', 'sim2': 'esim',
    'cpu': 'arm64', 'hardware': 'D53gAP', 'hardware_version': '8101',
    'storage_total': '64000000000', 'storage_free': '1060000000', 'battery': '82',
    'carrier': 'Bell 73.0', 'carrier_id': 'com.apple.Bell_ca',
    'sim_status': 'Готова', 'sim_status_code': 'kCTSIMSupportSIMStatusReady',
    'sim_tray': 'kCTSIMSupportSIMTrayInsertedWithSIM', 'telephony': 'true',
    'imsi': '302610361615379', 'protocol': '2', 'baseband_activation': 'V2',
    'partition': 'GUID_partition_scheme',
    'wireless_technology': 'kCTWirelessTechnologyLTE',
}

NODES = {
    'storage_type': {'state': 'read', 'value': 'TLC', 'tried': [], 'reason': '',
                     'source': 'ASPStorage/default-bits-per-cell'},
    'wifi_module': {'state': 'read', 'value': 'Low Temp WiFi (US)', 'tried': [], 'reason': '',
                    'source': 'AppleBCMWLANCore/ModuleInfo'},
    'wifi_serial': {'state': 'absent', 'value': '', 'tried': ['AppleBCMWLANCore'],
                    'reason': 'nand_syscfg', 'source': ''},
    'proximity': {'state': 'read', 'value': 'FWP0304J15SMVYAC', 'tried': [], 'reason': '',
                  'source': 'AppleH13CamIn/ProximitySensorSerialNumString'},
    'ambient': {'state': 'read', 'value': '131014405AF6', 'tried': [], 'reason': '',
                'source': 'AppleH13CamIn/AmbientLightSensorSerialNumString'},
    'dot_matrix': {'state': 'read', 'value': 'DN803132DRMN283QW', 'tried': [], 'reason': '',
                   'source': 'AppleH13CamIn/FrontIRStructuredLightProjectorModuleSerialNumString'},
    'front_ir': {'state': 'read', 'value': 'DNM027736ZDN9671E', 'tried': [], 'reason': '',
                 'source': 'AppleH13CamIn/FrontIRCameraModuleSerialNumString'},
    'cover': {'state': 'absent', 'value': '', 'tried': ['AppleH13CamIn', 'AppleSPU'],
              'reason': 'not_in_nodes', 'source': ''},
    'vibrator': {'state': 'absent', 'value': '', 'tried': ['AppleH13CamIn', 'AppleSPU'],
                 'reason': 'not_in_nodes', 'source': ''},
}

BATTERY = {'cycle_count': 125, 'cycle_count_entry': 132,
           'cycle_source': 'AppleSmartBatteryPack.BatteryData.CycleCount', 'design_capacity': 3254,
           'full_charge_capacity': 2960, 'capacity_ratio': 91, 'max_capacity_percent': 100}

PARTS = {'battery': 'F8Y0095128LM6YMA6', 'display': 'LPT5N-2841', 'board': 'F3Y03660MK4P5577'}

# The management answer: a supervised phone whose organization is not on the cable, and the
# same phone when the cloud configuration does carry it. Detection, never a change.
MDM = {'supervised': {'state': 'read', 'value': 'true',
                      'source': 'lockdown/com.apple.mobile.chaperone/DeviceIsChaperoned'},
       'organization': {'state': 'absent', 'value': '',
                        'source': 'lockdown/com.apple.mobile.cloud_configuration/CloudConfigurationDetails'},
       'organization_id': {'state': 'absent', 'value': '',
                           'source': 'lockdown/com.apple.mobile.cloud_configuration/CloudConfigurationDetails'},
       'enrollment_id': {'state': 'absent', 'value': '', 'source': 'lockdown/com.apple.mgmt.ExternalId'}}

MDM_ORG = {'supervised': {'state': 'read', 'value': 'true',
                          'source': 'lockdown/com.apple.mobile.chaperone/DeviceIsChaperoned'},
           'organization': {'state': 'read', 'value': 'Acme Manufacturing',
                            'source': 'lockdown/com.apple.mobile.cloud_configuration/CloudConfigurationDetails/OrganizationName'},
           'organization_id': {'state': 'read', 'value': 'A1B2C3D4',
                               'source': 'lockdown/com.apple.mobile.cloud_configuration/CloudConfigurationDetails/OrganizationUUID'},
           'enrollment_id': {'state': 'read', 'value': 'E-9F3A21',
                             'source': 'lockdown/com.apple.mgmt.ExternalId/ExternalId'}}

