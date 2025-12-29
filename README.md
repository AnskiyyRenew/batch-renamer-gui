# Batch Renamer GUI

A GUI-based batch file renaming tool built with Python and Tkinter, supporting suffix matching rules and regular expression replacement with preview, execution, and undo functionality.

## Features

- **Graphical Interface**: Intuitive and easy-to-use Tkinter GUI
- **Dual Rule Modes**: Supports both suffix mapping and regular expression renaming rules
- **Safe Preview**: Preview all rename operations before execution to avoid mistakes
- **Rule Management**: Add, delete, and sort multiple rules, applied in sequence
- **Undo Function**: Automatically generates operation logs with one-click undo
- **File Filtering**: Filter by file extensions and recursively scan subdirectories
- **Conflict Handling**: Intelligently handles file conflicts and existing file situations

## Requirements

- Python 3.8 or higher
- Requires tkinter module (included in Python standard library)

## Installation and Running

1. Save the script as `batch_renamer_gui.py`
2. Run in terminal:


## Usage

### Basic Workflow

1. **Select Directory**: Click "Browse" to choose the folder to process
2. **Set Filters**: Specify file extensions (e.g., png,jpg) and whether to scan subdirectories
3. **Add Rules**: Add renaming rules in the left panel
4. **Preview and Confirm**: Click "Scan and Preview" to see rename effects
5. **Execute Operation**: Click "Apply Rename" after confirming everything is correct
6. **Undo Operation**: Use "Undo Last Operation" to revert if needed

### Rule Types

#### Suffix Mapping Rules (Simple Mode)
- For simple suffix replacements, like `_day` → `_0`, `_night` → `_1`
- Format: Old and new suffixes separated by commas, quantities must match

**Example:**
- Old suffixes: `_day,_night`
- New suffixes: `_0,_1`
- Result: `image_day.png` → `image_0.png`, `image_night.png` → `image_1.png`

#### Regular Expression Rules (Advanced Mode)
- Use regular expressions for complex pattern matching and replacement
- Supports group references (e.g., `\1`, `\2`)

**Example:**
- Pattern: `^(p_a)_c(\.png)$`
- Replacement: `\1_1\2`
- Result: `p_a_c.png` → `p_a_1.png`

### Operation Instructions

- **Scan and Preview**: Generate rename preview based on current rules, showing operation status for each file
- **Apply Rename**: Execute rename operations from the preview, generating operation logs
- **Undo Last Operation**: Revert the most recent rename operation based on log files
- **Open Log Directory**: Quickly access the folder containing operation logs

## Usage Examples

### Example 1: Day/Night Image Renaming

Assume you have image files:
- `character_day.png`
- `character_night.png`
- `background_day.png`
- `background_night.png`

**Rule Settings:**
1. Rule type: Suffix mapping
2. Old suffixes: `_day,_night`
3. New suffixes: `_0,_1`
4. Extensions: `png`

**Rename Results:**
- `character_0.png`
- `character_1.png`
- `background_0.png`
- `background_1.png`

### Example 2: Game Resource File Renaming

Assume you have button texture files:
- `p_a.png` (normal state)
- `p_a_c.png` (pressed state)

**Rule Settings (two regular expression rules):**

**Rule A:**
- Pattern: `^(p_a)_c(\.png)$`
- Replacement: `\1_1\2`
- Result: `p_a_c.png` → `p_a_1.png`

**Rule B:**
- Pattern: `^(p_a)(\.png)$`
- Replacement: `\1_0\2`
- Result: `p_a.png` → `p_a_0.png`

## Important Notes

1. **Backup Important Files**: While undo functionality is provided, it's recommended to backup important files before processing
2. **Rule Order**: Rules execute in the order they are added; different orders may produce different results
3. **Filename Conflicts**: The tool automatically detects and marks conflicting files to avoid overwriting
4. **Regular Expressions**: Ensure correct pattern syntax when using regex rules; test with preview first
5. **Log Files**: Operation logs are saved in the target directory as `.rename_log_timestamp.json`

## Technical Details

- Uses safe file operation methods, supports cross-platform use
- Uses temporary files to handle filename case changes and avoid conflicts
- Supports file system links and filenames with special characters
- Provides detailed error messages and debugging information

## Troubleshooting

If you encounter issues:

1. **Cannot Run**: Check if Python version is 3.8+ and confirm tkinter is available
2. **Rules Not Working**: Check rule order and regular expression syntax
3. **Permission Errors**: Ensure you have read/write permissions for the target directory
4. **Undo Failure**: Check if log files are complete and target files exist

## License

This tool is an open source project, available for free use and modification.

---

**Tip**: When first using, practice with test files to familiarize yourself with the workflow before processing important files.
