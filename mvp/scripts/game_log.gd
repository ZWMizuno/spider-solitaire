class_name GameLog
extends RichTextLabel

## 战斗日志。控制行数与自动滚动，外面的控制器只管 say()。

const MAX_LINES := 40

var _lines: Array = []


func say(line: String) -> void:
	_lines.append(line)
	if _lines.size() > MAX_LINES:
		_lines.pop_front()
	self.text = "\n".join(PackedStringArray(_lines))
	scroll_to_line(maxi(0, get_line_count() - 1))


func clear_log() -> void:
	_lines.clear()
	text = ""


func line_count() -> int:
	return _lines.size()
