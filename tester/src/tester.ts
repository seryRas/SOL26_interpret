#!/usr/bin/env node
/**
 * An integration testing script for the SOL26 interpreter.
 *
 * IPP: You can implement the entire tool in this file if you wish, but it is recommended to split
 *      the code into multiple files and modules as you see fit.
 *
 *      Below, you have some code to get you started with the CLI argument parsing and logging setup,
 *      but you are **free to modify it** in whatever way you like.
 *
 * Author: Ondřej Ondryáš <iondryas@fit.vut.cz>
 *
 * AI usage notice: The author used OpenAI Codex to create the implementation of this
 *                  module based on its Python counterpart.
 */

import { existsSync, lstatSync, writeFileSync, readdirSync, statSync, mkdtempSync, rmSync } from "node:fs";
import { dirname, resolve, join } from "node:path";
import { parseArgs } from "node:util";
import { spawnSync } from "node:child_process";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";

import { TestReport, TestCaseDefinition, UnexecutedReason, UnexecutedReasonCode, TestCaseReport, TestResult, CategoryReport, TestCaseType } from "./models.js";
import { parseTestFile } from "./parser.js";

import { pino } from "pino";

const logger = pino({
  transport: {
    target: "pino-pretty",
    options: {
      colorize: true,
      destination: 2,
    },
  },
});

interface CliArguments {
  tests_dir: string;
  recursive: boolean;
  output: string | null;
  dry_run: boolean;
  include: string[] | null;
  include_category: string[] | null;
  include_test: string[] | null;
  exclude: string[] | null;
  exclude_category: string[] | null;
  exclude_test: string[] | null;
  verbose: number;
  regex_filters: boolean;
}

function writeResult(resultReport: TestReport, outputFile: string | null): void {
  /**
   * Writes the final report to the specified output file or standard output if no file is provided.
   */
  const resultJson = JSON.stringify(resultReport, null, 2);
  if (outputFile !== null) {
    writeFileSync(outputFile, resultJson, "utf8");
    return;
  }

  console.log(resultJson);
}

const DOUBLE_LETTER_SHORT_OPTION_NORMALIZATION = new Map<string, string>([
  ["-ic", "--include-category"],
  ["-it", "--include-test"],
  ["-ec", "--exclude-category"],
  ["-et", "--exclude-test"],
]);

const HELP_TEXT = [
  "Usage:",
  "  tester [options] tests_dir",
  "",
  "Positional arguments:",
  "  tests_dir                 Path to a directory with the test cases in the SOLtest format.",
  "",
  "Options:",
  "  -h, --help                Show this help message and exit.",
  "  -r, --recursive           Recursively search for test cases in subdirectories of the provided directory.",
  "  -o, --output <path>       The output file to write the test results to. If not provided, results will be printed to standard output.",
  "  --dry-run                 Perform a dry run: discover the test cases but don't actually execute them.",
  "  -i, --include <value>     Include only test cases with the specified name or category. Can be used multiple times to specify multiple criteria.Can be combined with -ic and -it.",
  "  -ic, --include-category <value>",
  "                            Include only test cases with the specified category. Can be used multiple times to specify multiple accepted categories. Can be combined with -it and -i.",
  "  -it, --include-test <value>",
  "                            Include only test cases with the specified name. Can be used multiple times to specify multiple accepted names. Can be combined with -ic and -i.",
  "  -e, --exclude <value>     Exclude test cases with the specified name or category. Can be used multiple times to specify multiple criteria.Can be combined with -ic and -it.",
  "  -ec, --exclude-category <value>",
  "                            Exclude test cases with the specified category. Can be used multiple times to specify multiple accepted categories. Can be combined with -it and -i.",
  "  -et, --exclude-test <value>",
  "                            Exclude test cases with the specified name. Can be used multiple times to specify multiple accepted names. Can be combined with -ic and -i.",
  "  -g                        When used, the filters specified with -i[ct]/-e[ct] will be interpreted as regular expressions instead of literal strings.",
  "  -v, --verbose             Enable verbose logging output (using once = INFO level, using twice = DEBUG level).",
];

const PARSE_OPTIONS = {
  help: { type: "boolean", short: "h", default: false },
  recursive: { type: "boolean", short: "r", default: false },
  output: { type: "string", short: "o" },
  "dry-run": { type: "boolean", default: false },
  include: { type: "string", short: "i", multiple: true },
  "include-category": { type: "string", multiple: true },
  "include-test": { type: "string", multiple: true },
  exclude: { type: "string", short: "e", multiple: true },
  "exclude-category": { type: "string", multiple: true },
  "exclude-test": { type: "string", multiple: true },
  "regex-filters": { type: "boolean", short: "g", default: false },
  verbose: { type: "boolean", short: "v", multiple: true },
} as const;

function normalizeArgv(argv: string[]): string[] {
  return argv.map((arg) => DOUBLE_LETTER_SHORT_OPTION_NORMALIZATION.get(arg) ?? arg);
}

function printHelp(): void {
  console.log(HELP_TEXT.join("\n"));
}

function listOrNull(values: string[] | undefined): string[] | null {
  if (values === undefined || values.length === 0) {
    return null;
  }

  return values;
}

function parseCliArgumentsRaw(argv: string[]) {
  return parseArgs({
    args: normalizeArgv(argv),
    options: PARSE_OPTIONS,
    allowPositionals: true,
    strict: true,
  } as const);
}

function parseArguments(): CliArguments {
  /**
   * Parses the command-line arguments and performs basic validation a sanitization.
   */
  let parsed: ReturnType<typeof parseCliArgumentsRaw>;

  try {
    parsed = parseCliArgumentsRaw(process.argv.slice(2));
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    console.error(message);
    process.exit(2);
  }

  const parsedValues = parsed.values;

  if (parsedValues["help"]) {
    printHelp();
    process.exit(0);
  }

  if (parsed.positionals.length !== 1 || parsed.positionals[0] === undefined) {
    console.error("Exactly one positional argument (tests_dir) is required.");
    process.exit(2);
  }

  const args: CliArguments = {
    tests_dir: resolve(parsed.positionals[0]),
    recursive: parsedValues["recursive"],
    output: parsedValues["output"] ?? null,
    dry_run: parsedValues["dry-run"],
    include: listOrNull(parsedValues["include"]),
    include_category: listOrNull(parsedValues["include-category"]),
    include_test: listOrNull(parsedValues["include-test"]),
    exclude: listOrNull(parsedValues["exclude"]),
    exclude_category: listOrNull(parsedValues["exclude-category"]),
    exclude_test: listOrNull(parsedValues["exclude-test"]),
    verbose: parsedValues["verbose"]?.length ?? 0,
    regex_filters: parsedValues["regex-filters"],
  };

  // Check source directory
  if (!existsSync(args.tests_dir) || !lstatSync(args.tests_dir).isDirectory()) {
    console.error("The provided path is not a directory.");
    process.exit(1);
  }

  // Warn if the output file already exists
  if (args.output !== null) {
    const outputParent = dirname(args.output);
    if (!existsSync(outputParent)) {
      console.error("The parent directory of the output file does not exist.");
      process.exit(1);
    }

    if (existsSync(args.output)) {
      logger.warn("The output file will be overwritten: %s", args.output);
    }
  }

  return args;
}

function findTestFiles(dir: string, recursive: boolean): string[] {
  const testFiles: string[] = [];
  const entries = readdirSync(dir);

  for (const entry of entries) {
    const fullPath = join(dir, entry);
    const stat = statSync(fullPath);

    if (stat.isDirectory()) {
      if (recursive) {
        testFiles.push(...findTestFiles(fullPath, recursive));
      }
    } else if (stat.isFile() && entry.endsWith(".test")) {
      testFiles.push(fullPath);
    }
  }

  return testFiles;
}

function matchesFilter(value: string, filters: string[] | null, isRegex: boolean): boolean {
  if (!filters) return false;
  for (const filter of filters) {
    const cleanFilter = filter.trim();
    if (isRegex) {
      if (new RegExp(cleanFilter).test(value)) return true;
    } else {
      if (value === cleanFilter) return true;
    }
  }
  return false;
}

function main(): void {
  /**
   * The main entry point for the SOL26 integration testing script.
   * It parses command-line arguments and executes the testing process.
   */

  // Set up logging
  // IPP: You do not have to use logging - but it is the recommended practice.
  //      See https://getpino.io/#/docs/api for more information.
  logger.level = "warn";

  // Parse the CLI arguments
  const args = parseArguments();

  // Enable debug or info logging if the verbose flag was set twice or once
  if (args.verbose >= 2) {
    logger.level = "debug";
  } else if (args.verbose === 1) {
    logger.level = "info";
  }

  // TODO: Your code for discovering and executing the test cases goes here.  
  const testFilePaths = findTestFiles(args.tests_dir, args.recursive);
  
  logger.info(`found ${testFilePaths.length} test files`);
  
  const parsedTests: TestCaseDefinition[] = [];
  const testsToExecute: { def: TestCaseDefinition, sourceCode: string }[] = [];
  const unexecuted: Record<string, UnexecutedReason> = {};
  
  const hasIncludeFilters = args.include !== null || args.include_category !== null || args.include_test !== null;

  for (const filePath of testFilePaths) {
    const result = parseTestFile(filePath);
    if (result === null) {
      const fallbackName = filePath.split(/[/\\]/).pop()?.replace(/\.test$/, "") ?? filePath;
      unexecuted[fallbackName] = new UnexecutedReason(UnexecutedReasonCode.MALFORMED_TEST_CASE_FILE, "Failed to parse test file");
      continue;
    }

    const test = result.def;
    parsedTests.push(test);

    let isIncluded = !hasIncludeFilters;

    if (hasIncludeFilters) {
      if (
        matchesFilter(test.name, args.include, args.regex_filters) ||
        matchesFilter(test.category, args.include, args.regex_filters) ||
        matchesFilter(test.category, args.include_category, args.regex_filters) ||
        matchesFilter(test.name, args.include_test, args.regex_filters)
      ) {
        isIncluded = true;
      }
    }

    if (isIncluded) {
      const isExcluded =
        matchesFilter(test.name, args.exclude, args.regex_filters) ||
        matchesFilter(test.category, args.exclude, args.regex_filters) ||
        matchesFilter(test.category, args.exclude_category, args.regex_filters) ||
        matchesFilter(test.name, args.exclude_test, args.regex_filters);

      if (isExcluded) {
        isIncluded = false;
      }
    }

    if (isIncluded) {
      testsToExecute.push(result);
    } 
    else {
      unexecuted[test.name] = new UnexecutedReason(UnexecutedReasonCode.FILTERED_OUT, "Filtered out by CLI arguments");
    }
  }

  logger.info(`successfully parsed tests: ${parsedTests.length}`);
  logger.info(`tests to execute after filtering: ${testsToExecute.length}`);

  const categoryReports: Record<string, CategoryReport> = {};

  if (testsToExecute.length > 0 && !args.dry_run) {
    const __filename = fileURLToPath(import.meta.url);
    const __dirname = dirname(__filename);
    const REPO_ROOT = process.env["REPO_ROOT"] ?? resolve(__dirname, "../../");

    const PARSE_SCRIPT = process.env["PARSE_SCRIPT"] ?? join(REPO_ROOT, "tester/sol_to_xml.py");
    const INT_SCRIPT = process.env["INT_SCRIPT"] ?? join(REPO_ROOT, "int/src/solint.py");
    const PYTHON_CMD = process.env["PYTHON_CMD"] ?? "python3";

    const tempDir = mkdtempSync(join(tmpdir(), "ipp-tester-"));
    let tempCounter = 0;

    for (const item of testsToExecute) {
      const test = item.def;
      const sourceCode = item.sourceCode;
      
      const testTempFile = join(tempDir, `test_${tempCounter}.in`);
      const parseOutXml = join(tempDir, `parsed_${tempCounter}.xml`);
      const interpretOut = join(tempDir, `int_out_${tempCounter}.txt`);
      tempCounter++;

      writeFileSync(testTempFile, sourceCode, "utf8");

      let parserExitCode: number | null = null;
      let parserStdout: string | null = null;
      let parserStderr: string | null = null;

      let interpretExitCode: number | null = null;
      let interpretStdout: string | null = null;
      let interpretStderr: string | null = null;
      let diffOutput: string | null = null;

      let resultStatus: TestResult = TestResult.PASSED;

      if (test.test_type === TestCaseType.PARSE_ONLY || test.test_type === TestCaseType.COMBINED) {
        const parserResult = spawnSync(PYTHON_CMD, [PARSE_SCRIPT, testTempFile], { encoding: "utf8" });
        parserExitCode = parserResult.status ?? 1;
        parserStdout = parserResult.stdout;
        parserStderr = parserResult.stderr;

        if (test.test_type === TestCaseType.COMBINED) {
          writeFileSync(parseOutXml, parserResult.stdout ?? "", "utf8");
        }

        const expParserCodes = test.expected_parser_exit_codes ?? [0];
        if (!expParserCodes.includes(parserExitCode)) {
          resultStatus = TestResult.UNEXPECTED_PARSER_EXIT_CODE;
        }
      } 
      else {
         writeFileSync(parseOutXml, sourceCode, "utf8");
      }

      if (resultStatus === TestResult.PASSED && (test.test_type === TestCaseType.EXECUTE_ONLY || test.test_type === TestCaseType.COMBINED)) {
        let intArgs = ["-s", parseOutXml];
        if (test.stdin_file) {
          intArgs.push("-i", test.stdin_file);
        }

        const iRes = spawnSync(PYTHON_CMD, [INT_SCRIPT, ...intArgs], { encoding: "utf8" });
        interpretExitCode = iRes.status ?? 1;
        interpretStdout = iRes.stdout;
        interpretStderr = iRes.stderr;

        const expIntCodes = test.expected_interpreter_exit_codes ?? [0];
        if (!expIntCodes.includes(interpretExitCode)) {
          resultStatus = TestResult.UNEXPECTED_INTERPRETER_EXIT_CODE;
        } 
        else if (interpretExitCode === 0 && test.expected_stdout_file) {
           writeFileSync(interpretOut, (interpretStdout ?? ""), "utf8");
           const diffRes = spawnSync("diff", [test.expected_stdout_file, interpretOut], { encoding: "utf8" });
           if (diffRes.status !== 0) {
             resultStatus = TestResult.INTERPRETER_RESULT_DIFFERS;
             diffOutput = diffRes.stdout ?? "Unknown diff outcome";
           }
        }
      }

      const tcReport = new TestCaseReport(
        resultStatus,
        parserExitCode,
        interpretExitCode,
        parserStdout,
        parserStderr,
        interpretStdout,
        interpretStderr,
        diffOutput
      );

      if (!categoryReports[test.category]) {
        categoryReports[test.category] = {
           total_points: 0,
           passed_points: 0,
           test_results: {}
        } as unknown as CategoryReport;
      }

      const catObj = categoryReports[test.category] as any;
      catObj.total_points += (test.points ?? 0);
      if (resultStatus === TestResult.PASSED) {
        catObj.passed_points += (test.points ?? 0);
      }
      catObj.test_results[test.name] = tcReport;
    }
    
    try {
      rmSync(tempDir, { recursive: true, force: true });
    } catch(e) {}
  }

  const report = new TestReport({ discovered_test_cases: parsedTests, unexecuted: unexecuted, results: categoryReports });
  writeResult(report, args.output);

  if (args.verbose >= 1 && !args.dry_run) {
    let totalPassed = 0;
    let totalTests = 0;
    for (const catName of Object.keys(categoryReports)) {
      const catObj = categoryReports[catName]!;
      for (const testName of Object.keys(catObj.test_results)) {
        totalTests++;
        if (catObj.test_results[testName]!.result === "passed") {
          totalPassed++;
        }
      }
    }
    logger.info(`Passed ${totalPassed}/${totalTests} test cases.`);
  }
}

main();
