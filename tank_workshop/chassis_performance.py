"""Native chassis rotation-speed output, applied after physical resource rebinding."""
import math
import xml.etree.ElementTree as ET


def validate_chassis_performance(values):
    if not isinstance(values,dict) or type(values.get('version')) is not int or values['version']!=1:
        raise ValueError('底盘性能需要版本1配置。')
    speed=values.get('rotation_speed')
    if isinstance(speed,bool) or not isinstance(speed,(int,float)) or not math.isfinite(speed) or speed<=0:
        raise ValueError('车身转速需要正数，单位为度/秒。')
    return float(speed)


def apply_chassis_performance(scene,vehicle):
    values=scene.settings.get('chassis_performance')
    if values is None:return {'applied':False,'game_tested':False}
    speed=validate_chassis_performance(values)
    holder=vehicle.find('chassis')
    if holder is None or not len(holder):raise ValueError('车身转速缺少主底盘定义。')
    target=holder[0].find('rotationSpeed')
    if target is None:target=ET.SubElement(holder[0],'rotationSpeed')
    before=target.text;target.text=format(speed,'.15g')
    return {'applied':True,'rotation_speed':speed,'units':'degrees_per_second','before':before,
            'path':'chassis/'+holder[0].tag+'/rotationSpeed','game_tested':False,
            'note':'静态名义转速，地形阻力、车速与驱动状态可能影响实战实际转速。'}
