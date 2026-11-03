// Provision do GenieACS para o ProvNOC: mantém atualizados os poucos dados que o painel
// "Roteador do cliente" usa. Sem ela, o GenieACS só guarda o que vem no Inform.
// Instale pela interface do GenieACS (Admin > Provisions) ou pela NBI:
//   PUT /provisions/provnoc   (corpo: este arquivo)
//   PUT /presets/provnoc      {"weight": 0, "channel": "provnoc", "events": {}, "precondition": "",
//                              "configurations": [{"type": "provision", "name": "provnoc"}]}
// Os números são a idade máxima do dado, em milissegundos: mais novo que isso, não pede de novo.
const agora = Date.now();
const MIN = 60 * 1000;

// TR-098 (InternetGatewayDevice)
declare("InternetGatewayDevice.DeviceInfo.UpTime", {value: agora - 5 * MIN});
declare("InternetGatewayDevice.LANDevice.1.WLANConfiguration.*.Enable", {value: agora - 15 * MIN});
declare("InternetGatewayDevice.LANDevice.1.WLANConfiguration.*.Standard", {value: agora - 24 * 60 * MIN});
declare("InternetGatewayDevice.LANDevice.1.Hosts.HostNumberOfEntries", {value: agora - 15 * MIN});

// TR-181 (Device)
declare("Device.DeviceInfo.UpTime", {value: agora - 5 * MIN});
declare("Device.WiFi.SSID.*.Enable", {value: agora - 15 * MIN});
declare("Device.WiFi.SSID.*.LowerLayers", {value: agora - 24 * 60 * MIN});
declare("Device.WiFi.Radio.*.OperatingFrequencyBand", {value: agora - 24 * 60 * MIN});
declare("Device.Hosts.HostNumberOfEntries", {value: agora - 15 * MIN});
