// Generated from: e2e\features\reception\appointment_calendar.feature
import { test } from "playwright-bdd";

test.describe('OPD appointment calendar', () => {

  test('Reception can open the appointment calendar', { tag: ['@EHP-PHASE-001-2.1', '@phase-2', '@screen-REC-03', '@security'] }, async ({ Given, When, Then, And, page }) => { 
    await Given('a staff user with valid credentials', null, { page }); 
    await When('the user opens the appointment calendar', null, { page }); 
    await Then('the calendar shows the selected branch context', null, { page }); 
    await And('appointment filters are available', null, { page }); 
  });

});

// == technical section ==

test.use({
  $test: [({}, use) => use(test), { scope: 'test', box: true }],
  $uri: [({}, use) => use('e2e\\features\\reception\\appointment_calendar.feature'), { scope: 'test', box: true }],
  $bddFileData: [({}, use) => use(bddFileData), { scope: "test", box: true }],
});

const bddFileData = [ // bdd-data-start
  {"pwTestLine":6,"pickleLine":6,"tags":["@EHP-PHASE-001-2.1","@phase-2","@screen-REC-03","@security"],"steps":[{"pwStepLine":7,"gherkinStepLine":7,"keywordType":"Context","textWithKeyword":"Given a staff user with valid credentials","stepMatchArguments":[]},{"pwStepLine":8,"gherkinStepLine":8,"keywordType":"Action","textWithKeyword":"When the user opens the appointment calendar","stepMatchArguments":[]},{"pwStepLine":9,"gherkinStepLine":9,"keywordType":"Outcome","textWithKeyword":"Then the calendar shows the selected branch context","stepMatchArguments":[]},{"pwStepLine":10,"gherkinStepLine":10,"keywordType":"Outcome","textWithKeyword":"And appointment filters are available","stepMatchArguments":[]}]},
]; // bdd-data-end