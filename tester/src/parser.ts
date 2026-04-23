import { readFileSync, existsSync } from "node:fs";
import { dirname, join, basename } from "node:path";
import { TestCaseDefinition, TestCaseType } from "./models.js";

export function parseTestFile(testFilePath: string): { def: TestCaseDefinition, sourceCode: string } | null {
  try {
    const fileContent = readFileSync(testFilePath, "utf8");
    const lines = fileContent.split(/\r?\n/);

    let description: string | null = null;
    let category: string | null = null;
    const expectedC: number[] = [];
    const expectedI: number[] = [];
    let points: number | null = null;

    let emptyLineIndex = -1;

    for (let i = 0; i < lines.length; i++) {
        const line = lines[i];
        if (line === undefined) {
             continue;
        }
        
        if (line.trim() === "") {
            emptyLineIndex = i;
            break;
        }

        if (line.startsWith("*** ")) {
            description = line.substring(4).trim();
        } 
        else if (line.startsWith("+++ ")) {
            category = line.substring(4).trim();
        } 
        else if (line.startsWith("!C! ")) {
            expectedC.push(parseInt(line.substring(4).trim(), 10));
        } 
        else if (line.startsWith("!I! ")) {
            expectedI.push(parseInt(line.substring(4).trim(), 10));
        } 
        else if (line.startsWith(">>> ")) {
            points = parseInt(line.substring(4).trim(), 10);
        }
    }

    if (emptyLineIndex === -1 || category === null || points === null || isNaN(points)) {
        console.error(`Missing metadata: emptyLineIndex=${emptyLineIndex}, category=${category}, points=${points}`);
        return null;
    }

    const sourceCode = lines.slice(emptyLineIndex + 1).join("\n");

    const dir = dirname(testFilePath);
    const baseNameWithoutExt = basename(testFilePath, ".test");
    const inFilePath = join(dir, `${baseNameWithoutExt}.in`);
    const outFilePath = join(dir, `${baseNameWithoutExt}.out`);

    const hasIn = existsSync(inFilePath);
    const hasOut = existsSync(outFilePath);

    const isXML = sourceCode.trim().startsWith("<?xml") || sourceCode.trim().startsWith("<program");
    
    let testType: TestCaseType;
    if (isXML) {
        testType = TestCaseType.EXECUTE_ONLY;
    } else {
        if (expectedC.length > 0 && expectedI.length === 0 && !hasIn && !hasOut) {
            testType = TestCaseType.PARSE_ONLY;
        } 
        else {
            testType = TestCaseType.COMBINED;
        }
    }

    const def = new TestCaseDefinition({
      name: baseNameWithoutExt,
      test_source_path: testFilePath,
      stdin_file: existsSync(inFilePath) ? inFilePath : null,
      expected_stdout_file: existsSync(outFilePath) ? outFilePath : null,
      test_type: testType,
      description: description,
      category: category,
      points: points,
      expected_parser_exit_codes: testType === TestCaseType.EXECUTE_ONLY ? null : (expectedC.length > 0 ? expectedC : [0]),
      expected_interpreter_exit_codes: testType === TestCaseType.PARSE_ONLY ? null : (expectedI.length > 0 ? expectedI : [0]),
    });

    return { def, sourceCode };
  } catch (error) {
    console.error(error); return null;
  }
}
