import csv
import json
import os
import sys
from collections import defaultdict
from typing import Dict, List, Any, Optional, Tuple

# ============================================
# CONFIGURATION - Set your file paths here
# ============================================
INPUT_CSV_FILE = "Input/definition.csv"  # Path to your input CSV file
OUTPUT_DIR = "output_tables"  # Directory where JSON files will be saved
# ============================================

# Data type definitions with their required/optional attributes
DATA_TYPE_CONFIG = {
    'SMALLINT': {'allowed_attrs': ['nullable', 'defaultValue', 'identity', 'identityStartWith', 'identityIncrementBy', 'comment']},
    'INTEGER': {'allowed_attrs': ['nullable', 'defaultValue', 'identity', 'identityStartWith', 'identityIncrementBy', 'comment']},
    'BIGINT': {'allowed_attrs': ['nullable', 'defaultValue', 'identity', 'identityStartWith', 'identityIncrementBy', 'comment']},
    'DECIMAL': {'required_attrs': ['precision', 'scale'], 'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'NUMERIC': {'required_attrs': ['precision', 'scale'], 'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'REAL': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'DOUBLE_PRECISION': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'SERIAL': {'allowed_attrs': ['nullable', 'defaultValue', 'identity', 'identityStartWith', 'identityIncrementBy', 'comment']},
    'BIGSERIAL': {'allowed_attrs': ['nullable', 'defaultValue', 'identity', 'identityStartWith', 'identityIncrementBy', 'comment']},
    'VARCHAR': {'required_attrs': ['length'], 'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'CHAR': {'required_attrs': ['length'], 'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'TEXT': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'DATE': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'TIME': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'TIMESTAMP': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'TIMESTAMPTZ': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'BOOLEAN': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'JSON': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'JSONB': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'UUID': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'BYTEA': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'INET': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'INTEGER_ARRAY': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'BIGINT_ARRAY': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'VARCHAR_ARRAY': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
    'TEXT_ARRAY': {'allowed_attrs': ['nullable', 'defaultValue', 'comment']},
}


def validate_data_type_attributes(data_type: str, attrs: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Validate that the attributes provided are appropriate for the data type"""
    errors = []
    data_type_upper = data_type.upper()

    if data_type_upper not in DATA_TYPE_CONFIG:
        return False, [f"Unknown data type: {data_type}"]

    config = DATA_TYPE_CONFIG[data_type_upper]

    # Check required attributes
    for required_attr in config.get('required_attrs', []):
        if required_attr not in attrs or attrs[required_attr] is None:
            errors.append(f"{data_type} requires '{required_attr}' attribute")

    # Check for invalid attributes
    allowed_attrs = set(config.get('allowed_attrs', []))
    provided_attrs = set(attrs.keys())
    invalid_attrs = provided_attrs - allowed_attrs

    # Remove internal/non-column attributes
    invalid_attrs = invalid_attrs - {'name', 'type'}

    if invalid_attrs:
        errors.append(f"{data_type} does not support these attributes: {', '.join(invalid_attrs)}")

    return len(errors) == 0, errors


def process_constraint_columns(columns_str: str) -> List[str]:
    """Process constraint columns string to list"""
    if not columns_str:
        return []
    return [col.strip() for col in columns_str.split(',') if col.strip()]


def clean_default_value(value: str) -> str:
    """
    Clean default value to match expected format:
    - Remove surrounding quotes for string literals
    - Keep SQL functions as is (CURRENT_TIMESTAMP, etc.)
    """
    if not value:
        return value
    
    value = value.strip()
    
    # If it's a SQL function/keyword, don't add quotes
    sql_keywords = ['CURRENT_TIMESTAMP', 'CURRENT_DATE', 'CURRENT_TIME', 'NOW()', 
                    'CURRENT_USER', 'SESSION_USER', 'SYSTEM_USER']
    
    # Check if it's a SQL function/keyword (case insensitive)
    for keyword in sql_keywords:
        if value.upper() == keyword or value.upper().startswith(keyword + '('):
            return value
    
    # If it has quotes already, remove them
    if value.startswith("'") and value.endswith("'"):
        return value[1:-1]
    
    # If it has double quotes, remove them
    if value.startswith('"') and value.endswith('"'):
        return value[1:-1]
    
    # Return as is for numeric/boolean values
    return value


def build_column(row: Dict[str, str], row_num: int) -> Tuple[Dict[str, Any], List[str]]:
    """Build column object from CSV row with validation"""
    warnings = []
    column = {
        "name": row['column_name'].strip(),
        "type": row['column_type'].strip()
    }

    data_type = column['type'].upper()
    attrs_to_check = {}

    # Handle VARCHAR/CHAR - length is required
    if data_type in ['VARCHAR', 'CHAR']:
        if row.get('length'):
            length = int(row['length'])
            if length <= 0:
                warnings.append(f"Row {row_num}: {data_type} length should be positive, got {length}")
            column['length'] = length
            attrs_to_check['length'] = length
        else:
            warnings.append(f"Row {row_num}: {data_type} should have 'length' specified")

    # Handle DECIMAL/NUMERIC - precision and scale are required
    elif data_type in ['DECIMAL', 'NUMERIC']:
        if row.get('precision'):
            precision = int(row['precision'])
            if precision <= 0:
                warnings.append(f"Row {row_num}: {data_type} precision should be positive, got {precision}")
            column['precision'] = precision
            attrs_to_check['precision'] = precision
        else:
            warnings.append(f"Row {row_num}: {data_type} should have 'precision' specified")

        if row.get('scale'):
            scale = int(row['scale'])
            if scale < 0:
                warnings.append(f"Row {row_num}: {data_type} scale should be non-negative, got {scale}")
            column['scale'] = scale
            attrs_to_check['scale'] = scale
        else:
            warnings.append(f"Row {row_num}: {data_type} should have 'scale' specified")

        # Additional validation: scale should be <= precision
        if 'precision' in column and 'scale' in column:
            if column['scale'] > column['precision']:
                warnings.append(f"Row {row_num}: {data_type} scale ({column['scale']}) cannot exceed precision ({column['precision']})")

    # Handle nullable - default false if not specified
    if row.get('nullable'):
        column['nullable'] = row['nullable'].lower() == 'true'
        attrs_to_check['nullable'] = column['nullable']

    # Handle defaultValue - clean it up
    if row.get('defaultValue'):
        cleaned_value = clean_default_value(row['defaultValue'])
        column['defaultValue'] = cleaned_value
        attrs_to_check['defaultValue'] = cleaned_value

    # Handle identity
    if row.get('identity'):
        column['identity'] = row['identity'].lower() == 'true'
        attrs_to_check['identity'] = column['identity']

        if column.get('identity'):
            if row.get('identityStartWith'):
                column['identityStartWith'] = int(row['identityStartWith'])
                attrs_to_check['identityStartWith'] = column['identityStartWith']
            if row.get('identityIncrementBy'):
                column['identityIncrementBy'] = int(row['identityIncrementBy'])
                attrs_to_check['identityIncrementBy'] = column['identityIncrementBy']

    # Validate data type attributes (removed 'unique' from allowed attrs)
    is_valid, validation_errors = validate_data_type_attributes(data_type, attrs_to_check)
    if not is_valid:
        for error in validation_errors:
            warnings.append(f"Row {row_num}: {error}")

    return column, warnings


def clean_column_data(column: Dict[str, Any]) -> Dict[str, Any]:
    """
    Clean column data to match expected structure:
    - Remove 'unique' field entirely (if present)
    - Remove 'comment' field entirely (if present)
    - Only include 'identityStartWith' and 'identityIncrementBy' if identity is true
    - Remove 'identity' if it's false
    """
    cleaned = {}
    
    # Required fields always present
    cleaned['name'] = column['name']
    cleaned['type'] = column['type']
    
    # Add nullable if present, default to false if not
    if 'nullable' in column:
        cleaned['nullable'] = column['nullable']
    else:
        cleaned['nullable'] = False
    
    # Add length for VARCHAR/CHAR
    if 'length' in column:
        cleaned['length'] = column['length']
    
    # Add precision and scale for DECIMAL/NUMERIC
    if 'precision' in column:
        cleaned['precision'] = column['precision']
    if 'scale' in column:
        cleaned['scale'] = column['scale']
    
    # Add defaultValue if present
    if 'defaultValue' in column:
        cleaned['defaultValue'] = column['defaultValue']
    
    # Only include identity if it's true
    if column.get('identity', False) is True:
        cleaned['identity'] = True
        if 'identityStartWith' in column:
            cleaned['identityStartWith'] = column['identityStartWith']
        if 'identityIncrementBy' in column:
            cleaned['identityIncrementBy'] = column['identityIncrementBy']
    
    # DO NOT include 'unique' field
    # DO NOT include 'comment' field
    
    return cleaned


def parse_csv_to_json(csv_file_path: str) -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
    """
    Parse CSV file and generate table JSON structures

    Args:
        csv_file_path: Path to the CSV file

    Returns:
        Tuple of (table_name_to_json_dict, list_of_warnings)
    """
    tables = defaultdict(lambda: {
        "schema": "public",
        "tableName": "",
        "version": "1.0",
        "columns": [],
        "constraints": {
            "primaryKeys": [],
            "uniqueKeys": [],
            "foreignKeys": []
        }
    })

    all_warnings = []

    try:
        with open(csv_file_path, 'r', encoding='utf-8') as file:
            reader = csv.DictReader(file)

            # Validate required columns
            required_columns = ['schema', 'tableName', 'column_name', 'column_type']
            missing_columns = [col for col in required_columns if col not in reader.fieldnames]
            if missing_columns:
                raise ValueError(f"Missing required columns: {', '.join(missing_columns)}")

            for row_num, row in enumerate(reader, start=2):
                # Skip empty rows
                if not row.get('column_name') or not row.get('column_type'):
                    continue

                table_key = (row['schema'].strip(), row['tableName'].strip())
                table = tables[table_key]

                # Set table metadata (only once per table)
                if not table['tableName']:
                    table['schema'] = row['schema'].strip()
                    table['tableName'] = row['tableName'].strip()
                    table['version'] = row.get('version', '1.0').strip() or '1.0'

                # Build and add column with validation
                column, warnings = build_column(row, row_num)
                
                # Clean column to match expected structure
                cleaned_column = clean_column_data(column)
                table['columns'].append(cleaned_column)
                all_warnings.extend(warnings)

                # Handle constraints
                constraint_type = row.get('constraint_type', '').upper().strip()
                if constraint_type:
                    constraint_name = row.get('constraint_name', '').strip()
                    constraint_columns = process_constraint_columns(row.get('constraint_columns', ''))

                    if not constraint_columns:
                        all_warnings.append(f"Row {row_num}: Constraint type '{constraint_type}' specified but no constraint_columns")
                        continue

                    if constraint_type == 'PRIMARY_KEY':
                        table['constraints']['primaryKeys'].append({
                            "name": constraint_name or f"pk_{table['tableName']}",
                            "columns": constraint_columns
                        })

                    elif constraint_type == 'UNIQUE_KEY':
                        table['constraints']['uniqueKeys'].append({
                            "name": constraint_name or f"uk_{table['tableName']}_{'_'.join(constraint_columns)}",
                            "columns": constraint_columns
                        })

                    elif constraint_type == 'FOREIGN_KEY':
                        referenced_table = row.get('referencedTable', '').strip()
                        referenced_columns = process_constraint_columns(row.get('referencedColumns', ''))

                        if not referenced_table or not referenced_columns:
                            all_warnings.append(f"Row {row_num}: FOREIGN_KEY missing referencedTable or referencedColumns")
                            continue

                        foreign_key = {
                            "name": constraint_name or f"fk_{table['tableName']}_{referenced_table}",
                            "columns": constraint_columns,
                            "referencedTable": referenced_table,
                            "referencedColumns": referenced_columns
                        }

                        if row.get('onDelete'):
                            foreign_key['onDelete'] = row['onDelete'].strip()
                        if row.get('onUpdate'):
                            foreign_key['onUpdate'] = row['onUpdate'].strip()

                        table['constraints']['foreignKeys'].append(foreign_key)

                    else:
                        all_warnings.append(f"Row {row_num}: Unknown constraint_type '{constraint_type}'")

    except FileNotFoundError:
        print(f"Error: CSV file '{csv_file_path}' not found")
        sys.exit(1)
    except Exception as e:
        print(f"Error parsing CSV: {str(e)}")
        sys.exit(1)

    # Convert to dictionary with table name as key
    result = {}
    for (schema, table_name), table_data in tables.items():
        # Use table name as the key for the JSON file
        result[table_name] = table_data

    return result, all_warnings


def generate_table_json_files(csv_file_path: str, output_dir: str):
    """
    Generate separate JSON files for each table (tablename.json)

    Args:
        csv_file_path: Path to the input CSV file
        output_dir: Directory to save the JSON files
    """
    print(f"\n📖 Reading input CSV: {csv_file_path}")
    tables, warnings = parse_csv_to_json(csv_file_path)

    # Print warnings
    if warnings:
        print("\n⚠️  Warnings:")
        for warning in warnings:
            print(f"  ⚠️  {warning}")
        print()

    if not tables:
        print("❌ No tables found in CSV")
        return

    # Create output directory
    os.makedirs(output_dir, exist_ok=True)

    # Write each table to a separate file using table name
    generated_files = []
    for table_name, table_data in tables.items():
        # Use the table name as the filename (e.g., products.json, orders.json)
        filename = f"{table_name}.json"
        filepath = os.path.join(output_dir, filename)

        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(table_data, f, indent=2, ensure_ascii=False)
            generated_files.append(filepath)
            print(f"✅ Created: {filepath}")
        except Exception as e:
            print(f"❌ Error writing {filename}: {str(e)}")

    print(f"\n📁 Generated {len(generated_files)} JSON file(s) in '{output_dir}/'")
    if warnings:
        print(f"  ⚠️  Generated with {len(warnings)} warning(s)")

    # Print summary of generated files
    print("\n📋 Generated files:")
    for filepath in generated_files:
        print(f"  • {os.path.basename(filepath)}")


def main():
    """Main function"""
    print("=" * 60)
    print("📊 CSV to JSON Table Generator")
    print("=" * 60)
    print(f"Input CSV:  {INPUT_CSV_FILE}")
    print(f"Output Dir: {OUTPUT_DIR}")
    print("=" * 60)

    # Check if input file exists
    if not os.path.exists(INPUT_CSV_FILE):
        print(f"\n❌ Error: Input CSV file '{INPUT_CSV_FILE}' not found!")
        print("\n📌 Please make sure:")
        print(f"  1. The file '{INPUT_CSV_FILE}' exists in the current directory")
        print("  2. Or update the INPUT_CSV_FILE variable with the correct path")
        sys.exit(1)

    generate_table_json_files(INPUT_CSV_FILE, OUTPUT_DIR)


if __name__ == "__main__":
    main()