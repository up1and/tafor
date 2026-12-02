<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1" language="zh_CN" sourcelanguage="en">
<context>
    <name>Chart</name>
    <message>
        <location filename="../../ui/qt/chart.ui" line="20"/>
        <source>Observation Charts</source>
        <translation>观测图表</translation>
    </message>
    <message>
        <location filename="../../ui/qt/chart.ui" line="48"/>
        <source>Latest 24 Hours</source>
        <translation>过去 24 小时</translation>
    </message>
    <message>
        <location filename="../../ui/qt/chart.ui" line="55"/>
        <source>-1 Day</source>
        <translation>-1 天</translation>
    </message>
    <message>
        <location filename="../../ui/qt/chart.ui" line="62"/>
        <source>-3 Hours</source>
        <translation>-3 小时</translation>
    </message>
    <message>
        <location filename="../../ui/qt/chart.ui" line="76"/>
        <source>+1 Day</source>
        <translation>+1 天</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/chart.py" line="562"/>
        <source>Save to Directory</source>
        <translation>保存到目录</translation>
    </message>
    <message>
        <location filename="../../ui/qt/chart.ui" line="69"/>
        <source>+3 Hours</source>
        <translation>+3 小时</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/chart.py" line="543"/>
        <source>Save</source>
        <translation>保存</translation>
    </message>
</context>
<context>
    <name>Core</name>
    <message>
        <location filename="../../core/parsers/metar.py" line="25"/>
        <source>NOSIG cannot coexist with BECMG or TEMPO</source>
        <translation>NOSIG 不能与 BECMG 或 TEMPO 同时存在</translation>
    </message>
    <message>
        <location filename="../../core/parsers/taf.py" line="297"/>
        <source>Weather phenomena should be present when visibility is 5000 m or less</source>
        <translation>能见度小于 5000 米时应有天气现象</translation>
    </message>
    <message>
        <location filename="../../core/parsers/taf.py" line="304"/>
        <source>BR and -DZ are not allowed when visibility is less than 1000 m</source>
        <translation>能见度小于 1000 米，BR、-DZ 不能有</translation>
    </message>
    <message>
        <location filename="../../core/parsers/taf.py" line="310"/>
        <source>FG and +DZ are not allowed when visibility is between 1000 m and 5000 m</source>
        <translation>能见度大于 1000 米、小于 5000 米，FG、+DZ 不能有</translation>
    </message>
    <message>
        <location filename="../../core/parsers/taf.py" line="316"/>
        <source>FG, FU, BR, HZ, SA, and DU are not allowed when visibility is greater than 5000 m</source>
        <translation>能见度大于 5000 米，FG、FU、BR、HZ、SA、DU 不能有</translation>
    </message>
    <message>
        <location filename="../../core/parsers/taf.py" line="361"/>
        <source>Showery precipitation should include convective clouds</source>
        <translation>阵性降水应包含对流云</translation>
    </message>
    <message>
        <location filename="../../core/parsers/taf.py" line="344"/>
        <source>NSW cannot coexist with other weather phenomena</source>
        <translation>NSW 不能和其他天气现象同时存在</translation>
    </message>
    <message>
        <location filename="../../core/parsers/taf.py" line="351"/>
        <source>BR, HZ, FG, and FU cannot coexist</source>
        <translation>BR，HZ，FG，FU 不能同时存在</translation>
    </message>
    <message>
        <location filename="../../core/parsers/taf.py" line="371"/>
        <source>The second cloud layer cannot be FEW</source>
        <translation>云组第二层云量不能为 FEW</translation>
    </message>
    <message>
        <location filename="../../core/parsers/taf.py" line="377"/>
        <source>The third cloud layer cannot be FEW or SCT</source>
        <translation>云组第三层云量不能为 FEW 或 SCT</translation>
    </message>
    <message>
        <location filename="../../core/parsers/taf.py" line="621"/>
        <source>The validated message differs slightly from the original</source>
        <translation>经过校验后的报文和原始报文有些不同</translation>
    </message>
    <message>
        <location filename="../../core/parsers/taf.py" line="627"/>
        <source>Message cannot be parsed correctly</source>
        <translation>报文无法被正确解析</translation>
    </message>
    <message>
        <location filename="../../core/sigmet/validator.py" line="67"/>
        <source>Start time cannot be less than the current time</source>
        <translation>起始时间不能小于当前时间</translation>
    </message>
    <message>
        <location filename="../../core/sigmet/validator.py" line="73"/>
        <source>Ending time must be greater than the beginning time</source>
        <translation>有效结束时间需要大于有效起始时间</translation>
    </message>
    <message>
        <location filename="../../core/sigmet/validator.py" line="79"/>
        <source>Valid period more than the permitted hours</source>
        <translation>有效期超过允许的时长</translation>
    </message>
    <message>
        <location filename="../../core/sigmet/validator.py" line="92"/>
        <source>The top flight level needs to be greater than the base flight level</source>
        <translation>顶高需要大于底高</translation>
    </message>
    <message>
        <location filename="../../core/taf/validator.py" line="137"/>
        <source>Weather phenomena conflict</source>
        <translation>天气现象冲突</translation>
    </message>
    <message>
        <location filename="../../core/taf/validator.py" line="153"/>
        <source>Gust speed must be greater than wind speed by at least 5</source>
        <translation>阵风速度应比风速至少大 5</translation>
    </message>
    <message>
        <location filename="../../core/taf/validator.py" line="181"/>
        <source>Cloud cover cannot be more than 8 oktas at the same height</source>
        <translation>同一高度的云量之和不能超过 8 个量</translation>
    </message>
    <message>
        <location filename="../../core/taf/validator.py" line="208"/>
        <source>Change group time more than {span} hours</source>
        <translation>变化组时间超过 {span} 小时</translation>
    </message>
    <message>
        <location filename="../../core/taf/validator.py" line="211"/>
        <source>Start time of change group is not correct</source>
        <translation>变化组起始时间不正确</translation>
    </message>
    <message>
        <location filename="../../core/taf/validator.py" line="214"/>
        <source>End time of change group is not correct</source>
        <translation>变化组结束时间不正确</translation>
    </message>
    <message>
        <location filename="../../core/taf/validator.py" line="238"/>
        <source>Time of change group is not correct</source>
        <translation>变化组时间不正确</translation>
    </message>
    <message>
        <location filename="../../core/taf/validator.py" line="289"/>
        <source>The time of temperature is not correct</source>
        <translation>温度组时间不正确</translation>
    </message>
    <message>
        <location filename="../../core/taf/validator.py" line="310"/>
        <source>The maximum temperature needs to be greater than the minimum temperature</source>
        <translation>最高温度需要大于最低温度</translation>
    </message>
    <message>
        <location filename="../../core/taf/validator.py" line="316"/>
        <source>The minimum temperature needs to be less than the maximum temperature</source>
        <translation>最低温度需要小于最高温度</translation>
    </message>
    <message>
        <location filename="../../core/taf/validator.py" line="346"/>
        <source>Trend valid time is not correct</source>
        <translation>趋势有效时间不正确</translation>
    </message>
    <message>
        <location filename="../../core/utils/time.py" line="174"/>
        <source>Just now</source>
        <translation>刚刚</translation>
    </message>
    <message>
        <location filename="../../core/utils/time.py" line="187"/>
        <source>{} seconds ago</source>
        <translation>{} 秒前</translation>
    </message>
    <message>
        <location filename="../../core/utils/time.py" line="189"/>
        <source>1 minute ago</source>
        <translation>1 分钟前</translation>
    </message>
    <message>
        <location filename="../../core/utils/time.py" line="189"/>
        <source>{} minutes ago</source>
        <translation>{} 分钟前</translation>
    </message>
    <message>
        <location filename="../../core/utils/time.py" line="191"/>
        <source>1 hour ago</source>
        <translation>1 小时前</translation>
    </message>
    <message>
        <location filename="../../core/utils/time.py" line="191"/>
        <source>{} hours ago</source>
        <translation>{} 小时前</translation>
    </message>
    <message>
        <location filename="../../core/utils/time.py" line="193"/>
        <source>1 day ago</source>
        <translation>1 天前</translation>
    </message>
    <message>
        <location filename="../../core/utils/time.py" line="193"/>
        <source>{} days ago</source>
        <translation>{} 天前</translation>
    </message>
    <message>
        <location filename="../../core/utils/time.py" line="195"/>
        <source>1 week ago</source>
        <translation>1 周前</translation>
    </message>
    <message>
        <location filename="../../core/utils/time.py" line="195"/>
        <source>{} weeks ago</source>
        <translation>{} 周前</translation>
    </message>
    <message>
        <location filename="../../core/utils/time.py" line="197"/>
        <source>1 month ago</source>
        <translation>1 个月前</translation>
    </message>
    <message>
        <location filename="../../core/utils/time.py" line="197"/>
        <source>{} months ago</source>
        <translation>{} 个月前</translation>
    </message>
    <message>
        <location filename="../../core/utils/time.py" line="198"/>
        <source>1 year ago</source>
        <translation>1 年前</translation>
    </message>
    <message>
        <location filename="../../core/utils/time.py" line="198"/>
        <source>{} years ago</source>
        <translation>{} 年前</translation>
    </message>
    <message>
        <location filename="../../core/taf/validator.py" line="170"/>
        <source>Cloud layers with different amounts should not share a height</source>
        <translation>不同云量的云层不应位于同一高度</translation>
    </message>
    <message>
        <location filename="../../core/taf/validator.py" line="188"/>
        <source>No cloud layer may be reported above an overcast layer</source>
        <translation>阴天云层之上不应再报云层</translation>
    </message>
    <message>
        <location filename="../../core/taf/validator.py" line="250"/>
        <source>Change group times overlap</source>
        <translation>变化组时间有重叠</translation>
    </message>
</context>
<context>
    <name>Editor</name>
    <message>
        <location filename="../../ui/qt/sigmet.ui" line="31"/>
        <source>Significant Weather</source>
        <translation>重要天气</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet.ui" line="41"/>
        <source>Tropical Cyclone</source>
        <translation>热带气旋</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet.ui" line="48"/>
        <source>Volcanic Ash</source>
        <translation>火山灰</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet.ui" line="55"/>
        <source>Airman&apos;s Weather</source>
        <translation>低空天气</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet.ui" line="84"/>
        <source>Template</source>
        <translation>模板</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet.ui" line="94"/>
        <source>Custom</source>
        <translation>自定义</translation>
    </message>
    <message>
        <location filename="../../ui/qt/taf_primary.ui" line="314"/>
        <source>Cancel</source>
        <translation>取消报</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="47"/>
        <source>Heading</source>
        <translation>报头</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="53"/>
        <source>Sequence</source>
        <translation>序号</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="63"/>
        <source>Beginning</source>
        <translation>起始时间</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="73"/>
        <source>Ending</source>
        <translation>结束时间</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="95"/>
        <source>Type</source>
        <translation>类型</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_ash.ui" line="101"/>
        <source>Volcano Name</source>
        <translation>火山名字</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="101"/>
        <source>Phenomenon</source>
        <translation>天气现象</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="143"/>
        <source>Position</source>
        <translation>位置</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="453"/>
        <source>Longitude</source>
        <translation>经度</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="469"/>
        <source>Latitude</source>
        <translation>纬度</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="191"/>
        <source>Observed / Forecast</source>
        <translation>观测 / 预报</translation>
    </message>
    <message>
        <location filename="../../ui/forms/sigmet.py" line="347"/>
        <source>Observed Time</source>
        <translation>观测时间</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="207"/>
        <source>From</source>
        <translation>来自</translation>
    </message>
    <message>
        <location filename="../../ui/forms/sigmet.py" line="347"/>
        <source>Forecast Time</source>
        <translation>预报时间</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="246"/>
        <source>Extent</source>
        <translation>范围</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="268"/>
        <source>Top</source>
        <translation>顶高</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_general.ui" line="199"/>
        <source>Base</source>
        <translation>底高</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_general.ui" line="189"/>
        <source>Format</source>
        <translation>格式</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="294"/>
        <source>Change</source>
        <translation>变化</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="300"/>
        <source>Speed</source>
        <translation>速度</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="402"/>
        <source>Direction</source>
        <translation>方向</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="412"/>
        <source>Intensity</source>
        <translation>强度</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="532"/>
        <source>Period and Location</source>
        <translation>时段和位置</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="538"/>
        <source>Initial Location</source>
        <translation>初始位置</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="548"/>
        <source>Final Location</source>
        <translation>最终位置</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="567"/>
        <source>Advisory Text</source>
        <translation>咨询报文</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="573"/>
        <source>Type advisory message here...</source>
        <translation>在此输入咨询报文...</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_cancel.ui" line="80"/>
        <source>Cancel Information</source>
        <translation>取消信息</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_custom.ui" line="86"/>
        <source>Text</source>
        <translation>文本
</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_general.ui" line="99"/>
        <source>Description</source>
        <translation>描述</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="111"/>
        <source>Typhoon Name</source>
        <translation>热带气旋名字</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="258"/>
        <source>Radius</source>
        <translation>半径</translation>
    </message>
    <message>
        <location filename="../../ui/qt/sigmet_typhoon.ui" line="447"/>
        <source>Final Position</source>
        <translation>最终位置</translation>
    </message>
    <message>
        <location filename="../../ui/qt/trend.ui" line="226"/>
        <source>Period</source>
        <translation>时段</translation>
    </message>
    <message>
        <location filename="../../ui/qt/trend.ui" line="209"/>
        <source>Wind</source>
        <translation>风向风速</translation>
    </message>
    <message>
        <location filename="../../ui/qt/trend.ui" line="97"/>
        <source>Gust</source>
        <translation>阵风</translation>
    </message>
    <message>
        <location filename="../../ui/qt/trend.ui" line="143"/>
        <source>Visibility</source>
        <translation>能见度</translation>
    </message>
    <message>
        <location filename="../../ui/qt/trend.ui" line="133"/>
        <source>Weather</source>
        <translation>天气现象</translation>
    </message>
    <message>
        <location filename="../../ui/forms/taf.py" line="138"/>
        <source>Cloud</source>
        <translation>云</translation>
    </message>
    <message>
        <location filename="../../ui/qt/trend.ui" line="123"/>
        <source>Cumulonimbus</source>
        <translation>积雨云</translation>
    </message>
    <message>
        <location filename="../../ui/qt/taf_primary.ui" line="105"/>
        <source>Datetime</source>
        <translation>日期</translation>
    </message>
    <message>
        <location filename="../../ui/qt/taf_primary.ui" line="290"/>
        <source>Normal</source>
        <translation>正常报</translation>
    </message>
    <message>
        <location filename="../../ui/qt/taf_primary.ui" line="300"/>
        <source>Correct</source>
        <translation>更正报</translation>
    </message>
    <message>
        <location filename="../../ui/qt/taf_primary.ui" line="307"/>
        <source>Amend</source>
        <translation>修订报</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/base.py" line="46"/>
        <source>Config Error</source>
        <translation>设置错误</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/base.py" line="47"/>
        <source>Please complete the basic configuration first, otherwise you cannot send messages correctly</source>
        <translation>请先完成基础设置，否则你可能不能发送报文</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/base.py" line="56"/>
        <source>Next</source>
        <translation>下一步</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/sigmet.py" line="240"/>
        <source>Encoding Significant Meteorological Information</source>
        <translation>编发重要气象情报</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/taf.py" line="43"/>
        <source>Change groups cannot be more than 5</source>
        <translation>变化组不能超过 5 组</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/taf.py" line="121"/>
        <source>Encoding Terminal Aerodrome Forecast</source>
        <translation>编发预报</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/trend.py" line="69"/>
        <source>Encoding Trend Forecast</source>
        <translation>编发趋势</translation>
    </message>
    <message>
        <location filename="../../ui/forms/sigmet.py" line="444"/>
        <source>Advisory message can not be decoded</source>
        <translation>咨询报文无法解析</translation>
    </message>
    <message>
        <location filename="../../ui/forms/taf.py" line="138"/>
        <source>Vertical Visibility</source>
        <translation>垂直能见度</translation>
    </message>
    <message>
        <location filename="../../ui/forms/taf.py" line="285"/>
        <source>Max Temperature</source>
        <translation>最高温</translation>
    </message>
    <message>
        <location filename="../../ui/forms/taf.py" line="288"/>
        <source>Min Temperature</source>
        <translation>最低温</translation>
    </message>
    <message>
        <location filename="../../ui/forms/taf.py" line="468"/>
        <source>Tips</source>
        <translation>提示</translation>
    </message>
    <message>
        <location filename="../../ui/forms/taf.py" line="469"/>
        <source>Do you want to change the message valid period to previous?</source>
        <translation>报文有效时段要变更为上一份吗？</translation>
    </message>
    <message>
        <location filename="../../ui/map/graphic.py" line="707"/>
        <source>Refresh</source>
        <translation>刷新</translation>
    </message>
    <message>
        <location filename="../../ui/map/graphic.py" line="710"/>
        <source>Layer</source>
        <translation>图层</translation>
    </message>
    <message>
        <location filename="../../ui/map/graphic.py" line="714"/>
        <source>Overlap</source>
        <translation>重叠</translation>
    </message>
    <message>
        <location filename="../../ui/map/graphic.py" line="840"/>
        <source>Polygon</source>
        <translation>多边形</translation>
    </message>
    <message>
        <location filename="../../ui/map/graphic.py" line="835"/>
        <source>Circle</source>
        <translation>圆</translation>
    </message>
    <message>
        <location filename="../../ui/map/graphic.py" line="841"/>
        <source>Line</source>
        <translation>线</translation>
    </message>
    <message>
        <location filename="../../ui/map/graphic.py" line="842"/>
        <source>Rectangular</source>
        <translation>矩形</translation>
    </message>
    <message>
        <location filename="../../ui/map/graphic.py" line="843"/>
        <source>Corridor</source>
        <translation>走廊</translation>
    </message>
    <message>
        <location filename="../../ui/map/graphic.py" line="844"/>
        <source>Entire</source>
        <translation>全区域</translation>
    </message>
    <message>
        <location filename="../../ui/map/graphic.py" line="910"/>
        <source>Trim Shapes</source>
        <translation>裁剪图形</translation>
    </message>
    <message>
        <location filename="../../ui/map/graphic.py" line="914"/>
        <source>Latest SIGMET/AIRMET</source>
        <translation>最新气象情报</translation>
    </message>
</context>
<context>
    <name>MainWindow</name>
    <message>
        <location filename="../../ui/qt/main.ui" line="40"/>
        <source>RECENT</source>
        <translation></translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="135"/>
        <source>TAF</source>
        <translation></translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="154"/>
        <source>METAR</source>
        <translation></translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="234"/>
        <source>Options</source>
        <translation>选项</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="242"/>
        <source>Help</source>
        <translation>帮助</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="261"/>
        <source>Terminal Aerodrome Forecast</source>
        <translation>预报</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="269"/>
        <source>Trend Forecast</source>
        <translation>趋势</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="277"/>
        <source>Significant Meteorological Information</source>
        <translation>重要气象情报</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="285"/>
        <source>Settings</source>
        <translation>设置</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="947"/>
        <source>About</source>
        <translation>关于</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="298"/>
        <source>Exit</source>
        <translation>退出</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="306"/>
        <source>None</source>
        <translation>无</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="311"/>
        <source>Report Issue</source>
        <translation>报告问题</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="316"/>
        <source>Documents</source>
        <translation>文档</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="332"/>
        <source>Alarm Sound</source>
        <translation>声音</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="608"/>
        <source>Check for Updates</source>
        <translation>检查更新</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="629"/>
        <source>New version found {}, do you want to download now?</source>
        <translation>发现新版本 {}，想现在下载么？</translation>
    </message>
    <message>
        <location filename="../../ui/panels/frame.py" line="32"/>
        <source>Dismiss</source>
        <translation>关闭</translation>
    </message>
    <message>
        <location filename="../../ui/panels/frame.py" line="33"/>
        <source>Snooze</source>
        <translation>暂停</translation>
    </message>
    <message>
        <location filename="../../ui/panels/frame.py" line="29"/>
        <source>Alarm</source>
        <translation>闹钟</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="342"/>
        <source>Previous Page</source>
        <translation>上一页</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="347"/>
        <source>Next Page</source>
        <translation>下一页</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="626"/>
        <source>The current version is already the latest version.</source>
        <translation>当前版本已经是最新版本</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="612"/>
        <source>Unable to get the latest version information.</source>
        <translation>无法获取最新版本信息</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="533"/>
        <source>Connection Error</source>
        <translation>连接错误</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="102"/>
        <source>Time to issue {}</source>
        <translation>发布 {}</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="224"/>
        <source>Issue</source>
        <translation>编发</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="116"/>
        <source>Time to update {}</source>
        <translation>更新 {}</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="227"/>
        <source>Unable to connect remote message data source, please check the settings or network status.</source>
        <translation>无法连接远程数据源，请检查设置或者网络状态。</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="533"/>
        <source>Unable to connect FIR information data source, please check the settings or network status.</source>
        <translation>无法获取情报区信息数据，请检查设置或者网络状态。</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="969"/>
        <source>Version</source>
        <translation>版本</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="352"/>
        <source>Remove License</source>
        <translation>删除证书</translation>
    </message>
    <message>
        <location filename="../../ui/panels/license.py" line="36"/>
        <source>Enter License</source>
        <translation>输入证书</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="579"/>
        <source>Remove license key? </source>
        <translation>删除注册信息？</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="580"/>
        <source>Remove license key? This will revert tafor to an unregistered state.</source>
        <translation>删除注册信息？这会恢复到未注册状态。</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="953"/>
        <source>Unregistered</source>
        <translation>未注册</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="950"/>
        <source>{} days remaining</source>
        <translation>剩余 {} 天</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="929"/>
        <source>Message Received</source>
        <translation>收到消息</translation>
    </message>
    <message>
        <location filename="../../ui/qt/main.ui" line="362"/>
        <source>Token</source>
        <translation>令牌</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="929"/>
        <source>Received a custom message.</source>
        <translation>收到一条自定义报文</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="276"/>
        <source>Trend Validation Failed</source>
        <translation>趋势校验失败</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="276"/>
        <source>The trend has been cleared, please resend</source>
        <translation>趋势已被清空，请重新发送</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="288"/>
        <source>Received a {} message</source>
        <translation>收到一份 {} 报文</translation>
    </message>
    <message>
        <location filename="../../ui/panels/logs.py" line="58"/>
        <source>View Logs</source>
        <translation>查看日志</translation>
    </message>
    <message>
        <location filename="../../ui/panels/logs.py" line="62"/>
        <source>Level</source>
        <translation>级别</translation>
    </message>
    <message>
        <location filename="../../ui/panels/logs.py" line="76"/>
        <source>Filter</source>
        <translation>过滤</translation>
    </message>
    <message>
        <location filename="../../ui/panels/logs.py" line="78"/>
        <source>Show lines containing</source>
        <translation>仅显示包含以下内容的行</translation>
    </message>
    <message>
        <location filename="../../ui/panels/logs.py" line="81"/>
        <source>Follow</source>
        <translation>跟随</translation>
    </message>
    <message>
        <location filename="../../ui/panels/license.py" line="44"/>
        <source>Enter your license key below</source>
        <translation>请在下方输入许可证密钥</translation>
    </message>
    <message>
        <location filename="../../ui/panels/license.py" line="64"/>
        <source>That license key doesn&apos;t appear to be valid</source>
        <translation>该许可证密钥似乎无效</translation>
    </message>
    <message>
        <location filename="../../ui/panels/logs.py" line="83"/>
        <source>Scroll to the newest line as it arrives</source>
        <translation>有新日志时自动滚动到最新一行</translation>
    </message>
</context>
<context>
    <name>Sender</name>
    <message>
        <location filename="../../ui/dialogs/send.py" line="294"/>
        <source>Send Message</source>
        <translation>发布报文</translation>
    </message>
    <message>
        <location filename="../../ui/qt/send.ui" line="23"/>
        <source>Message</source>
        <translation>报文</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="303"/>
        <source>Data has been sent to the serial port</source>
        <translation>已向串口发送数据</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="564"/>
        <source>Send</source>
        <translation>发送</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="298"/>
        <source>Send Failed</source>
        <translation>发送失败</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="568"/>
        <source>Resend</source>
        <translation>重新发送</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="510"/>
        <source>Cancel</source>
        <translation>取消</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="584"/>
        <source>Error</source>
        <translation>错误</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="371"/>
        <source>Validator Warning</source>
        <translation>校验提醒</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="372"/>
        <source>The message did not pass the validator, do you still want to send?</source>
        <translation>报文没有通过校验，你还要发送么？</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="568"/>
        <source>Sending</source>
        <translation>发送中</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="511"/>
        <source>Print</source>
        <translation>打印</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="290"/>
        <source>View Message</source>
        <translation>查看报文</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="623"/>
        <source>Raw Data</source>
        <translation>原始数据</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="377"/>
        <source>Resend Reminder</source>
        <translation>重新发送提醒</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="381"/>
        <source>Some part of the AFTN message may be updated, do you still want to resend?</source>
        <translation>部分 AFTN 报文内容可能会重新生成，你还要重新发送么？</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="612"/>
        <source>Priority Indicator</source>
        <translation>发报等级</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="613"/>
        <source>Send Address</source>
        <translation>发送地址</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="614"/>
        <source>Originator Address</source>
        <translation>本地地址</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="621"/>
        <source>Message Content</source>
        <translation>报文内容</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="622"/>
        <source>Sent Time</source>
        <translation>发布时间</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="357"/>
        <source>Limited functionality, please check the license information</source>
        <translation>功能受限，请检查许可证信息</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="301"/>
        <source>File has been uploaded to the host</source>
        <translation>文件已经上传至主机</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="379"/>
        <source>The file will be resent, do you want to continue?</source>
        <translation>文件会被重新发送，你需要继续么？</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="386"/>
        <source>Transmission Line Reminder</source>
        <translation>传输线路提醒</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="387"/>
        <source>Not a common transmission line, do you want to continue?</source>
        <translation>不是常用的传输线路，你需要继续么？</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="702"/>
        <source>Send Custom Message</source>
        <translation>发送自定义报文</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/send.py" line="305"/>
        <source>Received Messages</source>
        <translation>接收的报文</translation>
    </message>
    <message>
        <location filename="../../ui/qt/send.ui" line="49"/>
        <source>Canvas</source>
        <translation>画布</translation>
    </message>
</context>
<context>
    <name>Settings</name>
    <message>
        <location filename="../../ui/qt/setting.ui" line="14"/>
        <source>Settings</source>
        <translation>设置</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="30"/>
        <source>General</source>
        <translation>常规</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="229"/>
        <source>Message</source>
        <translation>报文</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="407"/>
        <source>Communication</source>
        <translation>通信</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="946"/>
        <source>Monitor</source>
        <translation>监控</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="90"/>
        <source>Run on system startup</source>
        <translation>开机自动启动</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="83"/>
        <source>Minimize to system tray when closed</source>
        <translation>关闭时最小化到系统托盘</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="1112"/>
        <source>Visibility has 5000 meters</source>
        <translation>能见度有 5000 米</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="1105"/>
        <source>Cloud height has 450 meters</source>
        <translation>云高有 450 米</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="161"/>
        <source>Backup</source>
        <translation>备份</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="205"/>
        <source>PATH</source>
        <translation></translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="177"/>
        <source>Export</source>
        <translation>导出</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="184"/>
        <source>Import</source>
        <translation>导入</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="198"/>
        <source>Browse</source>
        <translation>浏览</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="235"/>
        <source>Prefix</source>
        <translation>前缀</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="296"/>
        <source>Trend Identifier</source>
        <translation>趋势识别码</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="317"/>
        <source>Weather without intensity</source>
        <translation>无强度变化的天气现象</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="368"/>
        <source>Weather with intensity</source>
        <translation>有强度变化的天气现象</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="415"/>
        <source>Serial Parameters</source>
        <translation>串口参数</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="421"/>
        <source>Port</source>
        <translation>端口</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="435"/>
        <source>Baudrate</source>
        <translation>波特率</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="449"/>
        <source>Parity</source>
        <translation>校验位</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="478"/>
        <source>Bytesize</source>
        <translation>数据位</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="512"/>
        <source>Stopbits</source>
        <translation>停止位</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="550"/>
        <source>AFTN Parameters</source>
        <translation>AFTN 参数</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="590"/>
        <source>Channel</source>
        <translation>线路冠字</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="618"/>
        <source>Sequence Number</source>
        <translation>流水号</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="611"/>
        <source>Originator</source>
        <translation>用户单位</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="562"/>
        <source>Reset</source>
        <translation>复位</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="569"/>
        <source>Max Address</source>
        <translation>地址上限</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="1022"/>
        <source>TAF</source>
        <translation>预报</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="799"/>
        <source>Please separate multiple addresses by space</source>
        <translation>多个发报地址请以空格分隔</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="1062"/>
        <source>SIGMET</source>
        <translation>重要气象情报</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="817"/>
        <source>Data Source</source>
        <translation>数据源</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="952"/>
        <source>Late Monitoring</source>
        <translation>迟发监控</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="980"/>
        <source>Unit minutes</source>
        <translation>单位分钟</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="1010"/>
        <source>Sound Reminder and Volume</source>
        <translation>声音提醒和音量</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="1042"/>
        <source>Trend</source>
        <translation>趋势</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="882"/>
        <source>Auth Token</source>
        <translation>认证</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/setting.py" line="81"/>
        <source>OK</source>
        <translation>确定</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/setting.py" line="82"/>
        <source>Apply</source>
        <translation>应用</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/setting.py" line="83"/>
        <source>Cancel</source>
        <translation>取消</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="255"/>
        <source>Airport Code</source>
        <translation>机场代码</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/setting.py" line="370"/>
        <source>Configuration has been exported</source>
        <translation>配置已导出</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/setting.py" line="383"/>
        <source>Configuration has been imported</source>
        <translation>配置已导入</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/setting.py" line="388"/>
        <source>Open Configuration File</source>
        <translation>打开配置文件</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="50"/>
        <source>Interface Scaling</source>
        <translation>界面大小</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="140"/>
        <source>Normal</source>
        <translation>普通</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="145"/>
        <source>Large</source>
        <translation>大</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="150"/>
        <source>Largest</source>
        <translation>最大</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="111"/>
        <source>Windows Style</source>
        <translation>窗口风格</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="70"/>
        <source>24 hours</source>
        <translation>24 时制</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="75"/>
        <source>30 hours</source>
        <translation>30 时制</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="104"/>
        <source>Change group auto completion time</source>
        <translation>变化组时间自动补全</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="1119"/>
        <source>Weak precipitation participates verification</source>
        <translation>弱降水参与验证</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="651"/>
        <source>FTP Parameters</source>
        <translation>FTP 参数</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="909"/>
        <source>Host</source>
        <translation>主机</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/setting.py" line="193"/>
        <source>Login</source>
        <translation>登录</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/setting.py" line="189"/>
        <source>Done</source>
        <translation>完成</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/setting.py" line="185"/>
        <source>Retry</source>
        <translation>重试</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="118"/>
        <source>Enable debug mode</source>
        <translation>启用调试模式</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="625"/>
        <source>Sequence Length</source>
        <translation>流水号位</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="1005"/>
        <source>Restart Required</source>
        <translation>需要重启</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="65"/>
        <source>9 hours</source>
        <translation>9 时制</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="97"/>
        <source>TAF Specification</source>
        <translation>预报报文规格</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="1006"/>
        <source>Program need to restart to apply the configuration, do you wish to restart now?</source>
        <translation>程序需要重新启动才能应用配置，你是否希望立即重启？</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/setting.py" line="394"/>
        <source>Save Configuration File</source>
        <translation>保存配置文件</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="811"/>
        <source>Interface</source>
        <translation>接口</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="837"/>
        <source>Layer URL</source>
        <translation>图层地址</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="850"/>
        <source>Message URL</source>
        <translation>报文地址</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="860"/>
        <source>Background Service</source>
        <translation>后台服务</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="889"/>
        <source>Regeneration</source>
        <translation>重新生成</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="922"/>
        <source>Copy</source>
        <translation>复制</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="1093"/>
        <source>Validation</source>
        <translation>验证</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="1099"/>
        <source>TAF and Trend</source>
        <translation>预报和趋势</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="1143"/>
        <source>Layer</source>
        <translation>图层</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="1149"/>
        <source>Projection</source>
        <translation>投影</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="1165"/>
        <source>FIR Boundary</source>
        <translation>飞行情报区边界</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="1171"/>
        <source>Please enter a list of points with longitude and latitude coordinates of FIR, Json format, such as [[lon, lat], [lon, lat], ...]</source>
        <translation>请输入一个有情报区经纬度坐标点的列表，Json 格式，例如 [[lon, lat], [lon, lat], ...]</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/setting.py" line="146"/>
        <source>Regenerate Auth Token</source>
        <translation>重新生成认证令牌</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/setting.py" line="147"/>
        <source>Regenerating the token will cause the existing service to be unavailable due to authentication failure, are you sure you want to do this?</source>
        <translation>重新生成令牌将导致现有服务无法通过认证而不可用，你确定要这样做吗？</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/setting.py" line="286"/>
        <source>Format Error</source>
        <translation>格式错误</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="57"/>
        <source>Communication Protocol</source>
        <translation>通讯协议</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="248"/>
        <source>Bulletin Number</source>
        <translation>公报编号</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="289"/>
        <source>FIR Name</source>
        <translation>飞行情报区名称</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="964"/>
        <source>Delay Minutes</source>
        <translation>延迟分钟</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="993"/>
        <source>Alarm Volume</source>
        <translation>告警音量</translation>
    </message>
    <message>
        <location filename="../../ui/qt/setting.ui" line="306"/>
        <source>Weather Phenomena</source>
        <translation>天气现象</translation>
    </message>
    <message>
        <location filename="../../ui/dialogs/setting.py" line="276"/>
        <source>FIR boundary format is invalid. Please enter JSON coordinates like [[lon, lat], [lon, lat], ...], and make sure they form a valid polygon.</source>
        <translation>飞行情报区边界格式无效。请输入形如 [[lon, lat], [lon, lat], ...] 的 JSON 坐标，并确保能构成一个有效的多边形。</translation>
    </message>
    <message>
        <location filename="../../ui/main.py" line="1022"/>
        <source>Could not restart automatically, please start tafor again.</source>
        <translation>无法自动重启，请手动重新启动 tafor。</translation>
    </message>
</context>
<context>
    <name>Table</name>
    <message>
        <location filename="../../ui/qt/main_table.ui" line="128"/>
        <source>Search...</source>
        <translation>搜索...</translation>
    </message>
    <message>
        <location filename="../../ui/panels/tables.py" line="60"/>
        <source>Export Records</source>
        <translation>导出记录</translation>
    </message>
    <message>
        <location filename="../../ui/panels/tables.py" line="61"/>
        <source>Start Date</source>
        <translation>起始日期</translation>
    </message>
    <message>
        <location filename="../../ui/panels/tables.py" line="62"/>
        <source>End Date</source>
        <translation>结束日期</translation>
    </message>
    <message>
        <location filename="../../ui/panels/tables.py" line="65"/>
        <source>Export</source>
        <translation>导出</translation>
    </message>
    <message>
        <location filename="../../ui/panels/tables.py" line="98"/>
        <source>{} records found</source>
        <translation>查询到 {} 条记录</translation>
    </message>
    <message>
        <location filename="../../ui/panels/tables.py" line="113"/>
        <source>Save as CSV</source>
        <translation>保存为 CSV</translation>
    </message>
    <message>
        <location filename="../../ui/panels/tables.py" line="184"/>
        <source>Type</source>
        <translation>类型</translation>
    </message>
    <message>
        <location filename="../../ui/panels/tables.py" line="186"/>
        <source>Message Content</source>
        <translation>报文内容</translation>
    </message>
    <message>
        <location filename="../../ui/panels/tables.py" line="188"/>
        <source>Sent Time</source>
        <translation>发布时间</translation>
    </message>
    <message>
        <location filename="../../ui/panels/tables.py" line="190"/>
        <source>Check</source>
        <translation>查询</translation>
    </message>
    <message>
        <location filename="../../ui/panels/tables.py" line="441"/>
        <source>Selected message has been copied</source>
        <translation>已复制选取的报文</translation>
    </message>
</context>
</TS>
